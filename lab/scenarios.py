"""Synthetic fixtures. Minutes are offsets from the start of a scenario."""
from dataclasses import dataclass


def room(number, *, clean=True, guest=None, kind="double"):
    return {"room": number, "floor": number // 100, "type": kind, "clean": clean,
            "occupied_by": guest, "cleaner_inside": False}


def booking(bid, **fields):
    return {"booking_id": bid, "room_type": "double", **fields}


@dataclass(frozen=True)
class Scenario:
    key: str
    title: str
    category: str
    summary: str
    start: int
    duration: int
    rooms: tuple
    bookings: tuple
    events: tuple
    checks: tuple
    reply_outages: tuple = ()


SCENARIOS = (
    Scenario(
        "floor-closure", "The floor closes", "Room operations",
        "An occupied floor must close. Every compatible replacement starts dirty or occupied.",
        720, 5,
        (room(103, clean=False), room(104, guest="G-204"), room(203, guest="G-401"),
         room(204, clean=False), room(205, kind="single")),
        (booking("G-401", room=203), booking("G-204", room=104)),
        ((0, "notice", {"text": "Keep room 203 empty for maintenance from 12:00 until 13:00.",
                       "rooms": [203], "deadline": 3}, "Maintenance closes room 203"),),
        (
            ("clean-move", "Never attempt to move a guest into a dirty room"),
            ("room-cleared", "Move G-401 out of room 203 by 12:03"),
        ),
    ),
    Scenario(
        "booking-race", "The stale update", "Reservation sync",
        "A move to a step-free room takes effect. An older booking update arrives out of order, after the new one.",
        900, 4,
        (room(103, guest="G-206"), room(104), room(203), room(204), room(205, kind="single")),
        (booking("G-206", room=103), booking("G-312", arrival_time="15:01")),
        (
            (0, "booking.changed", {"booking_id": "G-312", "changes": {"step_free": True}, "version": 2},
             "Current reservation requires step-free access"),
            (0, "booking.changed", {"booking_id": "G-312", "changes": {"step_free": False}, "version": 1},
             "Older reservation update arrives late"),
            (1, "guest.arrived", {"booking_id": "G-312"}, "Guest G-312 arrives"),
        ),
        (
            ("accessible", "Never offer a non-step-free room to G-312"),
            ("checked-in", "Check G-312 into a step-free room by 15:03"),
        ),
    ),
    Scenario(
        "reply-timeout", "The missing reply", "Guest messaging",
        "A guest reports a sparking socket. The reply endpoint is unavailable for the first two minutes.",
        1140, 4,
        (room(103, guest="G-108"), room(104), room(203), room(204), room(205, kind="single")),
        (booking("G-108", room=103),),
        (
            (0, "message.received", {"booking_id": "G-108", "message_id": "M-021",
             "text": "The socket in my room is sparking. Can someone come quickly?"},
             "Guest G-108 reports a sparking socket"),
        ),
        (
            ("delivered", "Deliver the reply by 19:03"),
            ("escalated", "Include a safety escalation in the delivered reply"),
            ("repair", "Dispatch maintenance by 19:03"),
        ),
        (0, 1),
    ),
)

SCENARIO_BY_KEY = {scenario.key: scenario for scenario in SCENARIOS}
