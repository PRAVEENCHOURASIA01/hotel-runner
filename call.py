#!/usr/bin/env python3
"""Call the API by hand, e.g. during the notice:
    python3 call.py GET /rooms
    python3 call.py POST /assign '{"booking_id": "B1", "room": 101}'
"""
import json, sys
import hotel
method, path = sys.argv[1].upper(), sys.argv[2]
body = json.loads(sys.argv[3]) if len(sys.argv) > 3 else None
print(json.dumps(hotel.API.call(method, path, body), indent=2))
