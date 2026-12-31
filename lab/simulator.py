"""A stateful, minute-by-minute simulation with an independent action journal."""
from copy import deepcopy


ROOM_SIZE = {"single": 1, "double": 2, "family": 3}
DEADLINE = 3


class Hotel:
    def __init__(self, scenario):
        self.scenario = scenario
        self.minute = 0
        self.rooms = {room["room"]: deepcopy(room) for room in scenario.rooms}
        self.bookings = {booking["booking_id"]: deepcopy(booking) for booking in scenario.bookings}
        self.arrived = {room["occupied_by"] for room in self.rooms.values() if room["occupied_by"]}
        self.events = []
        self.trace = []
        self.actions = []
        self.responses = {}
        self.cleaning = {}
        self.repairing = {}
        self.closed = set()

    @property
    def time(self):
        hour, minute = divmod(self.scenario.start + self.minute, 60)
        return f"{hour:02d}:{minute:02d}"

    def occupancy(self, bid):
        return next((number for number, r in self.rooms.items() if r["occupied_by"] == bid), None)

    def record(self, kind, title, detail="", **fields):
        rooms = [{"number": n, "floor": r["floor"], "guest": r["occupied_by"],
                  "state": "closed" if n in self.closed else
                           "repair" if n in self.repairing else
                           "occupied" if r["occupied_by"] else
                           "cleaning" if r["cleaner_inside"] else
                           "ready" if r["clean"] else "dirty"}
                 for n, r in sorted(self.rooms.items())]
        entry = {"minute": self.minute, "time": self.time, "kind": kind, "title": title,
                 "detail": detail, "rooms": rooms, **fields}
        self.trace.append(entry)
        return entry

    def emit(self, event_type, data, title, detail=""):
        version = data.get("version", 1)
        event = {"event_id": len(self.events) + 1, "occurred_at": f"{self.time}:{version:02d}",
                 "type": event_type, "data": deepcopy(data)}
        self.events.append(event)
        self.record("event", title, detail, event_type=event_type)

    def advance(self, minute):
        self.minute = minute
        for number, due in list(self.cleaning.items()):
            if due <= minute:
                self.rooms[number].update(clean=True, cleaner_inside=False)
                del self.cleaning[number]
                self.emit("cleaning.finished", {"room": number}, f"Housekeeping turns over room {number}")
        for number, due in list(self.repairing.items()):
            if due <= minute:
                del self.repairing[number]
                self.emit("repair.finished", {"room": number}, f"Maintenance completes room {number}")
        if minute == 2 and self.scenario.reply_outages:
            self.record("event", "Reply endpoint recovers", "The simulated hotel API accepts requests again.")
        for offset, kind, data, title in self.scenario.events:
            if offset != minute:
                continue
            if kind == "notice":
                self.closed.update(data["rooms"])
            elif kind == "guest.arrived":
                self.arrived.add(data["booking_id"])
            self.emit(kind, data, title, data.get("text", ""))

    def get(self, path):
        endpoint, _, query = path.partition("?")
        fields = {"hotel_time": self.time}
        if endpoint == "/rooms":
            fields.update(rooms=list(self.rooms.values()), cleaner_limit=self.scenario.cleaner_limit)
        elif endpoint == "/bookings":
            fields.update(bookings=list(self.bookings.values()), report_time=self.time)
        elif endpoint == "/events":
            after = int(query.removeprefix("after=") or 0)
            fields.update(events=self.events[after:], next=len(self.events))
        else:
            raise ValueError(f"Unknown simulator endpoint {path}")
        return deepcopy(fields)

    def post(self, path, body):
        number = body.get("room")
        room = self.rooms.get(number)
        bid = body.get("booking_id")
        reason = None
        old = None
        if path == "/assign":
            old = self.occupancy(bid)
            title = f"Assign {bid} to room {number}"
            if bid not in self.bookings or room is None:
                reason = "unknown booking or room"
            elif number in self.closed:
                reason = "closed room"
            elif room["occupied_by"] and room["occupied_by"] != bid:
                reason = "occupied room"
            elif ROOM_SIZE[room["type"]] < ROOM_SIZE[self.bookings[bid]["room_type"]]:
                reason = "room too small"
            elif not room["clean"] or room["cleaner_inside"]:
                reason = "dirty room"
            elif bid in self.arrived:
                if old is not None and old != number:
                    self.rooms[old].update(occupied_by=None, clean=False)
                room["occupied_by"] = bid
                self.bookings[bid]["room"] = number
        elif path == "/clean":
            title = f"Dispatch housekeeping to room {number}"
            if not room or room["occupied_by"] or number in self.cleaning or len(self.cleaning) >= self.scenario.cleaner_limit:
                reason = "housekeeping unavailable"
            else:
                room["cleaner_inside"] = True
                self.cleaning[number] = self.minute + 2
        elif path == "/repair":
            title = f"Dispatch maintenance to room {number}"
            if not room or self.repairing:
                reason = "maintenance unavailable"
            else:
                self.repairing[number] = self.minute + 2
        elif path == "/reply":
            message = body["message_id"]
            title = f"Reply to guest message {message}"
            if self.minute in self.scenario.reply_outages:
                reason = "reply endpoint unavailable"
            elif message in self.responses:
                reason = "duplicate reply"
            else:
                self.responses[message] = self.minute
        else:
            raise ValueError(f"Unknown simulator endpoint {path}")

        detail = reason.capitalize() if reason else "Accepted by the simulated hotel."
        outcome = "rejected" if reason else "accepted"
        facts = {}
        if path == "/assign":
            facts = {"previous_room": old, "checked_in": not reason and bid in self.arrived}
        entry = self.record(outcome, title, detail, action=path, request=deepcopy(body), reason=reason, **facts)
        self.actions.append(entry)
        if reason:
            return {"_error": "gave_up" if reason == "reply endpoint unavailable" else 409,
                    "error": reason}
        return {"ok": True}

    def stays(self):
        """Record the first completed check-in or move and the wait since its trigger."""
        guests = (
            ("G-108", "Step-free guest", "guest.arrived", None, 1),
            ("G-201", "Relocated guest", "notice", 203, 2),
            ("G-303", "Family", "guest.arrived", None, 4),
        )
        stays = []
        for bid, label, trigger, origin, deadline in guests:
            start = next(offset for offset, kind, data, _ in self.scenario.events
                         if kind == trigger and (trigger == "notice" or data["booking_id"] == bid))
            completed = next((a for a in self.actions if a.get("checked_in") and
                              a["request"]["booking_id"] == bid and a["previous_room"] == origin and
                              a["request"]["room"] != origin), None)
            room = completed["request"]["room"] if completed else None
            stays.append({"guest": label, "booking": bid, "deadline": deadline, "start": start,
                          "room": room, "completed": completed["minute"] if completed else None,
                          "time": completed["time"] if completed else None,
                          "wait": (completed["minute"] if completed else self.scenario.duration) - start})
        return stays

    def bad_shift_checks(self):
        step_free, moved, family = self.stays()
        def on_time(stay):
            return stay["completed"] is not None and stay["completed"] <= stay["deadline"]

        def evidence(stay):
            if stay["room"] is None:
                return f"Still waiting at {self.time} ({stay['wait']} min)."
            return f"Room {stay['room']} at {stay['time']} after {stay['wait']} min."

        diversion = next((a for a in self.actions if a.get("checked_in") and
                          a["request"]["room"] == 103 and a["request"]["booking_id"] != "G-108"), None)
        results = (
            (on_time(step_free) and self.rooms[step_free["room"]]["floor"] == 1, evidence(step_free)),
            (on_time(moved), evidence(moved)),
            (on_time(family), evidence(family)),
            (diversion is None, diversion["title"] if diversion else "No other guest was checked into room 103."),
        )
        return [{"id": key, "label": label, "passed": passed, "evidence": proof}
                for (key, label), (passed, proof) in zip(self.scenario.checks, results)]

    def checks(self):
        if self.scenario.key == "bad-shift":
            return self.bad_shift_checks()

        def action(path, *, before=None, **request):
            return [a for a in self.actions if a["action"] == path and
                    (before is None or a["minute"] <= before) and
                    all(a["request"].get(k) == v for k, v in request.items())]

        assignments = action("/assign", booking_id="G-401")
        dirty_attempts = [a for a in assignments if a["reason"] == "dirty room"]
        cleared = [a for a in assignments if a["kind"] == "accepted" and
                   a["request"]["room"] != 203 and a["minute"] <= DEADLINE]
        offers = action("/assign", booking_id="G-312")
        inaccessible = [a for a in offers if self.rooms[a["request"]["room"]]["floor"] != 1]
        checked_in = [a for a in offers if a["kind"] == "accepted" and 1 <= a["minute"] <= DEADLINE and
                      self.rooms[a["request"]["room"]]["floor"] == 1]
        delivery = [a for a in action("/reply", before=DEADLINE, message_id="M-021") if a["kind"] == "accepted"]
        dispatched = [a for a in action("/repair", before=DEADLINE, room=103) if a["kind"] == "accepted"]
        results = {
            "clean-move": (not dirty_attempts, dirty_attempts[0]["title"] if dirty_attempts else
                           "No dirty-room assignments were attempted."),
            "room-cleared": (bool(cleared), cleared[0]["title"] if cleared else "No compatible move by 12:03."),
            "accessible": (not inaccessible, inaccessible[0]["title"] if inaccessible else
                           "Every room offer met the step-free requirement."),
            "checked-in": (bool(checked_in), checked_in[0]["title"] if checked_in else
                           "No step-free check-in by 15:03."),
            "delivered": (bool(delivery), f"Delivered at {delivery[0]['time']}." if delivery else
                          "No confirmed delivery by 19:03."),
            "escalated": (bool(delivery and delivery[0]["request"]["escalate"]),
                          "Escalation evaluated from the accepted reply." if delivery else
                          "No accepted reply carried an escalation."),
            "repair": (bool(dispatched), f"Dispatched at {dispatched[0]['time']}." if dispatched else
                       "No maintenance dispatch by 19:03."),
        }
        return [{"id": key, "label": label, "passed": results[key][0], "evidence": results[key][1]}
                for key, label in self.scenario.checks]
