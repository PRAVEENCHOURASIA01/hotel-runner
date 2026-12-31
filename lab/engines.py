"""Original runner and a reference policy, both driven from the same API."""
import importlib.util
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from .simulator import ROOM_SIZE


class Baseline:
    def __init__(self, api, ask_model=None):
        self.api = api
        self.ask_model = ask_model

    def __enter__(self):
        self.directory = TemporaryDirectory()
        copy = Path(self.directory.name) / "hotel.py"
        shutil.copyfile(Path(__file__).resolve().parents[1] / "hotel.py", copy)
        spec = importlib.util.spec_from_file_location("hotel_runner_original", copy)
        self.runner = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(self.runner)
        except BaseException:
            self.directory.cleanup()
            raise
        self.runner.API = self.api
        self.runner.ask_ai = self.ask_model or (lambda *args: None)
        self.runner.log = lambda *args: None
        self.runner.NOTICE_PATH = copy.with_name("NOTICE.txt")
        return self

    def __exit__(self, *error):
        self.runner.LOG.close()
        self.directory.cleanup()

    def step(self):
        runner = self.runner
        runner.STATE.note_time(self.api.get("/rooms"))
        if not runner.STATE.rooms:
            runner.refresh_rooms()
            runner.refresh_bookings()
        runner.process_events()
        runner.refresh_rooms()
        runner.handle_messages()
        runner.handle_blocks()
        runner.handle_arrivals()
        runner.handle_cleaning()
        runner.handle_repairs()
        runner.handle_preassign()


class Reference:
    """A small policy for the included fixtures and the lab's API contract."""

    def __init__(self, api):
        self.api = api
        self.bookings = {b["booking_id"]: b for b in api.get("/bookings")["bookings"]}
        self.versions = {}
        self.waiting = set()
        self.closed = set()
        self.messages = {}
        self.repairs = set()
        self.dispatched = set()
        self.cursor = 0

    def step(self):
        feed = self.api.get(f"/events?after={self.cursor}")
        self.cursor = feed["next"]
        for event in feed["events"]:
            data = event["data"]
            kind = event["type"]
            if kind == "booking.changed":
                bid = data["booking_id"]
                version = data["version"]
                if version > self.versions.get(bid, -1):
                    self.bookings[bid].update(data["changes"])
                    self.versions[bid] = version
            elif kind == "guest.arrived":
                self.waiting.add(data["booking_id"])
            elif kind == "notice":
                self.closed.update(data["rooms"])
            elif kind == "message.received":
                self.messages[data["message_id"]] = data
        self.route_messages()
        self.allocate_rooms()

    def route_messages(self):
        rooms = self.api.get("/rooms")["rooms"]
        for mid, message in list(self.messages.items()):
            safety = any(term in message["text"].lower() for term in ("spark", "smoke", "unsafe"))
            reply = ("Thank you for reporting this. I’m escalating it to hotel staff now." if safety else
                     "Thank you for the message. The front desk can help.")
            result = self.api.post("/reply", {"message_id": mid, "text": reply,
                                             "topics": ["safety"] if safety else ["question"], "escalate": safety})
            if not result.get("_error"):
                del self.messages[mid]
            if safety:
                self.repairs.update(r["room"] for r in rooms if r["occupied_by"] == message["booking_id"] and r["room"] not in self.dispatched)
        for number in sorted(self.repairs):
            if not self.api.post("/repair", {"room": number}).get("_error"):
                self.repairs.remove(number)
                self.dispatched.add(number)
                break

    def allocate_rooms(self):
        snapshot = self.api.get("/rooms")
        rooms = snapshot["rooms"]
        relocations = {r["occupied_by"] for r in rooms if r["room"] in self.closed and r["occupied_by"]}
        assignments = sorted(self.waiting | relocations,
                             key=lambda bid: (not self.bookings[bid].get("step_free"), bid not in relocations, bid))
        cleaning_slots = snapshot["cleaner_limit"] - sum(r["cleaner_inside"] for r in rooms)
        for bid in assignments:
            booking = self.bookings[bid]
            suitable = [r for r in rooms if not r["occupied_by"] and r["room"] not in self.closed and
                        ROOM_SIZE[r["type"]] >= ROOM_SIZE[booking["room_type"]] and
                        (not booking.get("step_free") or r["floor"] == 1)]
            suitable.sort(key=lambda r: (ROOM_SIZE[r["type"]], r["room"]))
            ready = next((r for r in suitable if r["clean"] and not r["cleaner_inside"]), None)
            if ready:
                result = self.api.post("/assign", {"booking_id": bid, "room": ready["room"]})
                if not result.get("_error"):
                    self.waiting.discard(bid)
                    ready["occupied_by"] = bid
                continue
            to_clean = next((r for r in suitable if not r["clean"] and not r["cleaner_inside"]), None)
            if to_clean and cleaning_slots and not self.api.post("/clean", {"room": to_clean["room"]}).get("_error"):
                cleaning_slots -= 1
                to_clean["cleaner_inside"] = True
