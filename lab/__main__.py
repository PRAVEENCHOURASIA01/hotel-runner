"""Run the hotel scenarios and export a trace for the website or CI."""
import argparse
import json
from contextlib import nullcontext
from pathlib import Path

from .engines import Baseline, Reference
from .scenarios import SCENARIOS, SCENARIO_BY_KEY
from .simulator import Hotel


def run(scenario, engine, ask_model=None):
    hotel = Hotel(scenario)
    hotel.record("start", "Scenario ready", scenario.summary)
    runner = Baseline(hotel, ask_model) if engine == "baseline" else nullcontext(Reference(hotel))
    with runner as active:
        for minute in range(scenario.duration + 1):
            hotel.advance(minute)
            active.step()
    checks = hotel.checks()
    passed = sum(check["passed"] for check in checks)
    hotel.record("finish", "Evaluation complete", f"{passed} of {len(checks)} checks passed.")
    result = {"engine": engine, "checks": checks, "passed": passed, "trace": hotel.trace,
            "interpretation": "local model" if ask_model else "rules"}
    if scenario.key == "bad-shift":
        result.update(stays=hotel.stays(), duration=scenario.duration)
    return result


def evaluate(scenarios, engines, ask_model=None):
    return {"schema": 1, "scenarios": [
        {"id": s.key, "title": s.title, "category": s.category, "summary": s.summary,
         "runs": {engine: run(s, engine, ask_model) for engine in engines}}
        for s in scenarios
    ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", nargs="?", choices=(*SCENARIO_BY_KEY, "all"), default="all")
    parser.add_argument("--engine", choices=("baseline", "reference", "both"), default="both")
    parser.add_argument("--output", type=Path, help="Write the full JSON evidence report.")
    parser.add_argument("--strict", action="store_true", help="Exit 1 if a selected run fails any check.")
    parser.add_argument("--local-model", metavar="NAME", help="Use a model served on this computer with baseline.")
    parser.add_argument("--model-api", choices=("ollama", "openai"), default="ollama")
    parser.add_argument("--model-url", help="Server origin, for example http://127.0.0.1:11434.")
    args = parser.parse_args()

    ask_model = None
    if args.local_model:
        if args.engine != "baseline":
            parser.error("--local-model requires --engine baseline")
        from .local_model import LocalModel
        try:
            ask_model = LocalModel(args.local_model, args.model_api, args.model_url)
        except ValueError as error:
            parser.error(str(error))
    elif args.model_url or args.model_api != "ollama":
        parser.error("--model-url and --model-api require --local-model")

    scenarios = SCENARIOS if args.scenario == "all" else (SCENARIO_BY_KEY[args.scenario],)
    engines = ("baseline", "reference") if args.engine == "both" else (args.engine,)
    report = evaluate(scenarios, engines, ask_model)
    if ask_model:
        report["model"] = {"name": ask_model.name, "api": ask_model.api,
                           "successful_responses": ask_model.successes, "fallbacks": ask_model.fallbacks}
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    has_failure = False
    for scenario in report["scenarios"]:
        print(scenario["title"])
        for engine, result in scenario["runs"].items():
            print(f"  {engine:9} {result['passed']}/{len(result['checks'])}")
            for stay in result.get("stays", ()):
                outcome = (f"room {stay['room']} at {stay['time']}" if stay["room"]
                           else "still waiting at end of replay")
                print(f"    {stay['guest']}: {outcome} ({stay['wait']} min)")
            for check in result["checks"]:
                if not check["passed"]:
                    has_failure = True
                    print(f"    FAIL  {check['label']} ({check['evidence']})")
    if ask_model:
        print(f"Local model: {ask_model.successes} usable responses, {ask_model.fallbacks} rule fallbacks.")
        if ask_model.last_error:
            print(f"Most recent fallback: {ask_model.last_error}.")
        if not ask_model.successes and ask_model.fallbacks:
            return 2
    return int(args.strict and has_failure)


if __name__ == "__main__":
    raise SystemExit(main())
