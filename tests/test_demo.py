import contextlib
import copy
import io
import json
import unittest
from unittest.mock import patch

from agent_eval_kit.cli import main
from agent_eval_kit.demo import _calibration_checks, format_demo_report


class DemoCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            cls.exit_code = main(["demo", "--format", "json"])
        cls.report = json.loads(output.getvalue())

    def test_cli_runs_the_real_matrix_and_calibrates_expected_outcomes(self):
        self.assertEqual(self.exit_code, 0)
        self.assertEqual(self.report["schema"], "agent-eval/demo/v1")
        self.assertTrue(self.report["ok"])
        self.assertTrue(all(self.report["checks"].values()))
        matrix = self.report["matrix"]
        self.assertEqual(matrix["schema"], "agent-eval/matrix/v1")
        self.assertFalse(matrix["ok"])
        self.assertEqual((matrix["runs"], matrix["passed"]), (6, 2))
        self.assertEqual(matrix["ranking"][0]["candidate"], "success")
        cards = {
            candidate["id"]: [run["scorecard"] for case in candidate["cases"] for run in case["results"]]
            for candidate in matrix["results"]
        }
        self.assertEqual([card["exit_code"] for card in cards["failure"]], [3, 3])
        self.assertTrue(all(card["timed_out"] for card in cards["timeout"]))
        self.assertTrue(all(card["exit_code"] is None for card in cards["timeout"]))

    def test_calibration_rejects_a_misreported_trial(self):
        matrix = copy.deepcopy(self.report["matrix"])
        timeout = next(candidate for candidate in matrix["results"] if candidate["id"] == "timeout")
        timeout["cases"][0]["results"][0]["scorecard"]["timed_out"] = False
        self.assertFalse(_calibration_checks(matrix)["timeout"])

    def test_text_summary_and_failed_calibration_exit(self):
        summary = format_demo_report(self.report)
        self.assertIn("success: 2 passed, 0 failed, 0 timed out", summary)
        self.assertIn("failure: 0 passed, 2 failed, 0 timed out", summary)
        self.assertIn("timeout: 0 passed, 0 failed, 2 timed out", summary)
        self.assertIn("Calibration: PASS", summary)
        report = copy.deepcopy(self.report)
        report["ok"] = False
        report["checks"]["timeout"] = False
        output = io.StringIO()
        with patch("agent_eval_kit.cli.run_demo", return_value=report), contextlib.redirect_stdout(output):
            self.assertEqual(main(["demo"]), 1)
        self.assertIn("Calibration: FAIL", output.getvalue())
        self.assertIn("Failed checks: timeout", output.getvalue())


if __name__ == "__main__":
    unittest.main()
