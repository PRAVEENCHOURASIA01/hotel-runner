#!/usr/bin/env python3
"""Web dashboard for the hotel runner.

    HOTEL_KEY=hotel_xxx python3 dashboard.py      # then open http://localhost:8765

Start/stop the run with a button, watch rooms, guests, messages and the log
live, and send API calls by hand (useful for the notice).
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import hotel

PORT = int(os.environ.get("PORT", 8765))
RUN = {"thread": None}


def running():
    return RUN["thread"] is not None and RUN["thread"].is_alive()


def start():
    if running():
        return
    hotel.STOP["flag"] = False
    hotel.STATE = hotel.State()      # fresh day
    hotel.LINES.clear()
    t = threading.Thread(target=run_safe, daemon=True)
    RUN["thread"] = t
    t.start()


def run_safe():
    try:
        hotel.main()
    except SystemExit as e:
        hotel.log(f"exit: {e}")
    except Exception as e:  # keep the dashboard alive, show the crash
        import traceback
        hotel.log("CRASH: " + repr(e) + "\n" + traceback.format_exc())


def snapshot():
    S = hotel.STATE
    rooms = []
    for room, r in sorted(S.rooms.items(), key=lambda kv: str(kv[0])):
        rooms.append({"room": room, "floor": hotel.floor_of(r), "type": hotel.room_type(r),
                      "occupied_by": r.get("occupied_by"), "clean": r.get("clean"),
                      "cleaner_inside": r.get("cleaner_inside"), "broken": room in S.broken,
                      "reserved_for": next((b for b, rm in S.reserved.items() if rm == room), None)})
    waiting = [b for b in S.arrived - S.housed]
    bookings = []
    for bid, b in S.bookings.items():
        bookings.append({k: b.get(k) for k in ("booking_id", "guest", "room_type", "children", "step_free",
                                                "status", "room", "comment", "arrival_time", "checkout_due")}
                        | {"waiting": bid in waiting, "cancelled": bool(b.get("_cancelled"))})
    return {"running": running(), "hotel_time": S.hotel_time, "rooms": rooms, "bookings": bookings,
            "waiting": waiting, "notices": S.notices, "repairing": S.repairing,
            "repair_queue": S.repair_queue, "replied": len(S.replied),
            "ai": bool(hotel.AI_KEY), "log": hotel.LINES[-400:]}


PAGE = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Hotel runner</title>
<style>
body{font:14px system-ui,sans-serif;margin:0;background:#f4f6f9;color:#1b2430}
header{display:flex;gap:16px;align-items:center;padding:12px 20px;background:#13294b;color:#fff}
header h1{font-size:18px;margin:0;flex:1}
#clock{font:600 22px ui-monospace,monospace}
button{font:600 14px system-ui;padding:8px 16px;border:0;border-radius:6px;cursor:pointer}
#start{background:#2e9e5b;color:#fff}#stop{background:#c0392b;color:#fff}
main{display:grid;grid-template-columns:1fr 1fr;gap:16px;padding:16px 20px}
section{background:#fff;border-radius:8px;padding:12px 14px;box-shadow:0 1px 2px #0002;min-width:0}
h2{font-size:14px;margin:0 0 8px;text-transform:uppercase;letter-spacing:.04em;color:#556}
.floors{display:flex;flex-direction:column-reverse;gap:6px}
.floor{display:flex;gap:6px}
.room{flex:1;border-radius:6px;padding:6px;font-size:12px;border:2px solid transparent;min-height:46px}
.room b{font-size:14px}.free{background:#dff5e6}.dirty{background:#fde8c8}.occ{background:#dbe7fb}
.cleaning{background:#efe0fb}.broken{border-color:#c0392b}.res{outline:2px dashed #2e9e5b}
#notices div{background:#fff3cd;border-left:4px solid #e0a800;padding:8px;margin-bottom:6px;font-weight:600}
#log{font:12px ui-monospace,monospace;white-space:pre-wrap;height:420px;overflow:auto;background:#0f1724;color:#d7e0ea;padding:10px;border-radius:6px}
#log .a{color:#7ee2a8}#log .r{color:#9cc3ff}#log .w{color:#ffb4a8}#log .n{color:#ffe08a}
table{width:100%;border-collapse:collapse;font-size:12px}td,th{padding:3px 5px;border-bottom:1px solid #eee;text-align:left;vertical-align:top}
tr.wait{background:#ffe1dc}tr.cx{color:#aaa;text-decoration:line-through}
.wide{grid-column:1/-1}#bk{max-height:320px;overflow:auto}
input,select{font:13px ui-monospace,monospace;padding:6px;border:1px solid #ccd;border-radius:5px}
#out{font:12px ui-monospace,monospace;white-space:pre-wrap;max-height:200px;overflow:auto;background:#f4f6f9;padding:6px}
.legend span{display:inline-block;padding:2px 6px;border-radius:4px;margin-right:4px;font-size:11px}
</style></head><body>
<header><h1>Hotel runner</h1><span id="ai"></span><span id="clock">--:--</span>
<button id="start" onclick="post('/start')">Start program</button><button id="stop" onclick="post('/stop')">Stop</button></header>
<main>
<section class="wide" id="noticebox" style="display:none"><h2>Notice</h2><div id="notices"></div></section>
<section><h2>Rooms</h2><div class="legend"><span class="free">free+clean</span><span class="dirty">dirty</span><span class="cleaning">cleaner in</span><span class="occ">occupied</span><span style="border:2px solid #c0392b">broken</span><span style="outline:2px dashed #2e9e5b">reserved</span></div><br>
<div class="floors" id="rooms"></div><p id="rep"></p></section>
<section><h2>Log</h2><label><input type="checkbox" id="follow" checked> follow</label><div id="log"></div></section>
<section class="wide"><h2>Bookings <span id="wc"></span></h2><div id="bk"></div></section>
<section class="wide"><h2>Call the API by hand</h2>
<select id="m"><option>GET</option><option>POST</option></select>
<select id="p"><option>/rooms</option><option>/bookings</option><option>/status</option><option>/assign</option><option>/clean</option><option>/repair</option><option>/reply</option></select>
<input id="b" size="60" placeholder='{"booking_id":"...","room":101}'> <button onclick="call()">Send</button>
<div id="out"></div></section>
</main>
<script>
const esc=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
async function post(u,body){const r=await fetch(u,{method:'POST',body:body?JSON.stringify(body):undefined});return r.json()}
async function call(){const b=document.getElementById('b').value.trim();
 const r=await post('/call',{method:m.value,path:p.value,body:b?JSON.parse(b):null});
 out.textContent=JSON.stringify(r,null,2)}
function cls(l){return /ASSIGN/.test(l)?'a':/REPLY|REPAIR|CLEAN/.test(l)?'r':/NOTICE|!!!/.test(l)?'n':/WAITING|FAIL|CRASH|-> [45]\d\d/.test(l)?'w':''}
async function tick(){
 let s;try{s=await (await fetch('/state')).json()}catch(e){return}
 clock.textContent=s.hotel_time||'--:--';ai.textContent=s.ai?'AI on':'rules only';
 start.disabled=s.running;start.style.opacity=s.running?.4:1;stop.disabled=!s.running;
 const fl={};s.rooms.forEach(r=>(fl[r.floor]??=[]).push(r));
 rooms.innerHTML=Object.keys(fl).sort().map(f=>'<div class="floor">'+fl[f].map(r=>{
  const c=r.cleaner_inside?'cleaning':r.occupied_by?'occ':r.clean?'free':'dirty';
  return `<div class="room ${c} ${r.broken?'broken':''} ${r.reserved_for?'res':''}"><b>${r.room}</b> ${r.type}<br>${esc(r.occupied_by||r.reserved_for||'')}</div>`}).join('')+'</div>').join('');
 rep.textContent=`Repair: ${s.repairing||'idle'}  queue: ${s.repair_queue.join(', ')||'-'}   messages replied: ${s.replied}`;
 noticebox.style.display=s.notices.length?'':'none';notices.innerHTML=s.notices.map(n=>'<div>'+esc(n)+'</div>').join('');
 wc.textContent=s.waiting.length?`- ${s.waiting.length} WAITING FOR A ROOM`:'';
 const bs=s.bookings.sort((a,b)=>(b.waiting-a.waiting)||String(a.arrival_time).localeCompare(String(b.arrival_time)));
 bk.innerHTML='<table><tr><th>id</th><th>guest</th><th>type</th><th>kids</th><th>step free</th><th>status</th><th>room</th><th>arrive / out</th><th>comment</th></tr>'+bs.map(b=>
  `<tr class="${b.waiting?'wait':''} ${b.cancelled?'cx':''}"><td>${esc(b.booking_id)}</td><td>${esc(b.guest)}</td><td>${esc(b.room_type)}</td><td>${esc(b.children)}</td><td>${b.step_free?'yes':''}</td><td>${esc(b.status)}</td><td>${esc(b.room)}</td><td>${esc(b.arrival_time||b.checkout_due)}</td><td>${esc(b.comment)}</td></tr>`).join('')+'</table>';
 log.innerHTML=s.log.map(l=>`<div class="${cls(l)}">${esc(l)}</div>`).join('');
 if(follow.checked)log.scrollTop=log.scrollHeight;
}
setInterval(tick,1000);tick();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, obj, ctype="application/json"):
        data = obj.encode() if isinstance(obj, str) else json.dumps(obj, default=str).encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/state":
            self.send(snapshot())
        else:
            self.send(PAGE, "text/html; charset=utf-8")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        if self.path == "/start":
            start()
            self.send({"ok": True})
        elif self.path == "/stop":
            hotel.STOP["flag"] = True
            self.send({"ok": True})
        elif self.path == "/call":
            resp = hotel.API.call(body.get("method", "GET"), body.get("path", "/status"), body.get("body"))
            hotel.log(f"MANUAL {body.get('method')} {body.get('path')} {body.get('body')} -> {resp}")
            self.send(resp)
        else:
            self.send({"error": "unknown"})


if __name__ == "__main__":
    if not hotel.KEY:
        raise SystemExit("Set HOTEL_KEY first.")
    print(f"Dashboard on http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
