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
