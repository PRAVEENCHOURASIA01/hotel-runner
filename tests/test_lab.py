import json
import unittest
from pathlib import Path
from unittest.mock import patch

from lab.__main__ import evaluate
from lab.local_model import LocalModel
from lab.scenarios import SCENARIOS


class ScenarioTests(unittest.TestCase):
    def test_reports_capture_the_original_regressions(self):
        failed = {
            "bad-shift": {"bad-access", "bad-family", "bad-capacity"},
            "floor-closure": {"clean-move"},
            "booking-race": {"accessible", "checked-in"},
            "reply-timeout": {"delivered", "escalated"},
        }
        report = evaluate(SCENARIOS, ("baseline", "reference"))
        for scenario in report["scenarios"]:
            with self.subTest(scenario=scenario["id"]):
                baseline = scenario["runs"]["baseline"]
                reference = scenario["runs"]["reference"]
                self.assertEqual({c["id"] for c in baseline["checks"] if not c["passed"]},
                                 failed[scenario["id"]])
                self.assertTrue(all(c["passed"] for c in reference["checks"]))
                for result in (baseline, reference):
                    self.assertEqual(result["trace"][0]["kind"], "start")
                    self.assertEqual(result["trace"][-1]["kind"], "finish")

    def test_bad_shift_exposes_the_tradeoff_in_actual_waits(self):
        scenario = SCENARIOS[0]
        self.assertEqual(scenario.key, "bad-shift")
        runs = evaluate((scenario,), ("baseline", "reference"))["scenarios"][0]["runs"]
        baseline = runs["baseline"]["stays"]
        reference = runs["reference"]["stays"]
        self.assertEqual([(stay["room"], stay["wait"]) for stay in baseline], [(None, 5), (103, 0), (None, 5)])
        self.assertEqual([(stay["room"], stay["wait"]) for stay in reference], [(103, 0), (204, 2), (205, 4)])
        cleaning = [event for event in runs["reference"]["trace"] if event.get("action") == "/clean"]
        self.assertEqual([(event["minute"], event["request"]["room"]) for event in cleaning],
                         [(0, 204), (2, 205)])

    def test_report_is_repeatable_and_matches_site(self):
        site = json.loads((Path(__file__).resolve().parents[1] / "docs" / "runs.json").read_text())
        self.assertEqual(evaluate(SCENARIOS, ("baseline", "reference")), site)


class LocalModelTests(unittest.TestCase):
    def test_model_endpoints_and_fallback(self):
        for api, answer in (
            ("ollama", {"message": {"content": '{"topics":["safety"],"needs_repair":true}'}}),
            ("openai", {"choices": [{"message": {"content": '{"topics":["safety"],"needs_repair":true}'}}]}),
        ):
            with self.subTest(api=api):
                model = LocalModel("example", api)
                with patch.object(model.opener, "open") as response:
                    handle = response.return_value.__enter__.return_value
                    handle.read.return_value = json.dumps(answer).encode()
                    self.assertEqual(model("Classify")["topics"], ["safety"])
                    handle.read.return_value = b"invalid"
                    self.assertIsNone(model("Classify"))
                    self.assertEqual((model.successes, model.fallbacks), (1, 1))

    def test_remote_endpoint_is_rejected(self):
        with self.assertRaises(ValueError):
            LocalModel("example", "openai", "https://example.com")
