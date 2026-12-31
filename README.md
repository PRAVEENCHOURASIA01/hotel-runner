# Hotel Runner

Hotel Runner simulates tricky hotel shifts and checks how automation responds. Run the original
automation and a small reference policy on the same synthetic property, then inspect which rules
each one broke and the timeline behind every decision.

[Open the interactive replay](https://praveenchourasia01.github.io/hotel-runner/)

## What the lab tests

| Scenario | Disruption | Evidence |
| --- | --- | --- |
| The bad shift | A closure, two early arrivals, and one cleaner compete for the last suitable rooms | Room choices, actual waits, and deadlines for all three guests |
| The floor closes | An occupied room closes while replacement rooms are dirty or occupied | Whether the move targeted a clean room and finished by the deadline |
| The stale update | A newer step-free requirement arrives before an older revision | Whether unsuitable rooms were offered and the guest checked in on time |
| The missing reply | The reply API drops requests for two simulated minutes | Whether the reply was delivered with a safety escalation and maintenance dispatched |

In the flagship replay, the original passes 1 of 4 checks and the reference passes all 4.
Across all four fixtures, the original passes 3 of 11 checks and the reference passes all 11. The reference policy prioritizes a clean
relocation, applies booking revisions by version, and retains unconfirmed messages for retry.
It also reads the structured room list supplied by the lab's closure fixture. The original runner
interprets the notice text.

## Run the lab

Python 3.10 or newer. The default run uses the Python standard library, a synthetic property, and
an in-memory API. It works offline and requires no credentials.

```sh
python3 -m lab bad-shift
python3 -m lab
python3 -m lab booking-race --engine baseline
python3 -m lab --engine reference --strict
python3 -m lab --output docs/runs.json
python3 -m http.server 8766 --bind 127.0.0.1 --directory docs
```

The first command replays the flagship scenario through both runners and prints each guest’s room and wait.
Open [the local preview](http://127.0.0.1:8766) while the server is running. The static site reads
the generated report, including room snapshots, API actions, and check evidence. A default replay
returns exit code 0 so both policies can be compared. Use `--strict` for exit code 1 on failed checks.

### Optional local model

Use an already-running local model server with its actual model name. The baseline can use an
Ollama or OpenAI-compatible chat endpoint for the original runner's text interpretation. The
scenario clock, fixtures, and pass criteria stay deterministic. Model output may vary. Local runs
report the number of usable completions and fallback calls. If all attempted calls fall back, the
CLI exits with code 2.

```sh
python3 -m lab reply-timeout --engine baseline --local-model YOUR_OLLAMA_MODEL
python3 -m lab floor-closure --engine baseline --local-model YOUR_LOCAL_MODEL \
  --model-api openai --model-url http://127.0.0.1:1234
```

## Project layout

- `lab/scenarios.py` defines synthetic fixtures and their checks.
- `lab/simulator.py` simulates the hotel, records actions, and evaluates the checks.
- `lab/engines.py` drives the original Python runner and the reference policy through the same simulated API.
- `docs/` contains the GitHub Pages site and generated replay data.
- `hotel.py`, `dashboard.py`, and `call.py` are the original take-home runner, dashboard, and API CLI.

Run `python3 -m unittest discover -s tests` to verify the scenarios, checked-in replay data, and model
client behavior. GitHub Pages serves the `/docs` folder from the `main` branch.

## Where it can go next

The current release is a self-contained test lab. The next product milestone is to reproduce
a workflow a hotel software team already tests by hand, then connect that team's staging system
using an adapter. That pilot can establish which events, actions, and check evidence need to be
supported before building integrations for specific property management systems.

## Original take-home

The assignment automated a simulated 20-room hotel for one day. It covered bookings, room
assignments, cleaning, repairs, guest messages, and a maintenance notice. The historical final
score was 75/100, including 7/30 for room assignments. Those results came from the assignment
environment and use a different scorecard from the scenario lab.

To run the original dashboard against an authorized training endpoint, configure the variables in
`.env.example`, then run `python3 dashboard.py`. The standalone lab is the entry point for reproducing
the scenarios on this site.
