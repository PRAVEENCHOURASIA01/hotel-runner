# Hotel runner

A program that runs a pretend 20-room hotel for a day through the hotel API: it gives arriving
guests rooms, follows booking comments, keeps rooms clean, answers guest messages, sends the
repair person, and deals with the mid-day notice.

Python standard library only. Optional AI: a local model through Ollama (used in the final run:
`gemma4:12b`), or Gemini / Anthropic.

## Run it

```bash
cp .env.example .env        # put your HOTEL_KEY in it
python3 dashboard.py        # open http://localhost:8765, click "Start program"
```

`python3 hotel.py` runs without the dashboard. `python3 call.py GET /rooms` calls the API by hand.

## Files

| File | What it does |
|---|---|
| `hotel.py` | The program: API client, decisions, main loop |
| `dashboard.py` | Local web page: live rooms, bookings, log, start/stop, manual API calls |
| `call.py` | One API call from the command line |

## How it decides

The main loop runs about 3 times a second:

1. **Events** – reads new events once each (the server repeats some and sends some out of order),
   remembers cancellations, keeps newer changes over the hourly booking report.
2. **Messages** – topics from the AI, checked by keyword rules so refund and safety are never
   missed (also against messages pretending to be instructions). `escalate` is true only for refund
   or safety. Replies never promise money. Broken things send the repair person; safety jobs go first.
3. **Notice** – the AI turns it into rooms to empty and a time window; rules check the reading
   ("above floor 3" = floor 4 only, "tomorrow" = rest of the day). Guests in those rooms are moved,
   the rooms cleaned first, and no one new is put there.
4. **Arrivals** – `pick_room` keeps only rooms that are big enough, on the right floor (step_free or
   a comment), not broken, not closed by the notice and not taken, then prefers the exact size.
   Rooms are held 90 minutes before arrival and re-checked when the guest arrives.
5. **Cleaning** – both cleaners kept busy: notice rooms first, then rooms held for arrivals, then the
   longest-dirty room. Never a room with a guest in it.

Every API call retries on 503/504 (the old system), within 5 requests a second.

## Final run: 75 / 100

Comments 15/15, cleaning 10/10, messages and repairs 18.3/20, notice 25/25, rooms 7/30.

What went wrong and what changed after:

- The AI read "nobody can stay above floor 3" as floors 3 **and** 4, so four guests were moved for
  no reason and two arriving guests had no room. Fixed with the rules check above.
- A guest who had left still "held" a room, so a later guest waited and left. Rooms are now judged
  by the live room list.
- A comment saying the stairs were no longer a problem was overridden by the step_free flag. Now
  followed.
- Two manual fixes during the run made things worse (a move without good reason, a room assigned
  before it was clean).

Ideas not done yet: don't use up rooms that upcoming arrivals need when moving guests for a notice,
and alert loudly when a guest has waited a few minutes with no room available.
