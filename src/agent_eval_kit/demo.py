"""Deterministic, model-free calibration of the normal evaluation matrix."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import time
from typing import Any

from .runner import evaluate_matrix


def _simulate(mode: str, task: str) -> int:
    """Act as a synthetic candidate without accessing files or the network."""
    if mode == "success":
        print(task)
        return 0
    if mode == "failure":
        print("wrong answer")
        return 3
    if mode == "timeout":
        time.sleep(8)
        return 0
    print("unknown synthetic candidate", file=sys.stderr)
    return 2


def run_demo() -> dict[str, Any]:
    """Exercise the same matrix runner used by the CLI with known outcomes."""
    argv = [sys.executable, "-m", "agent_eval_kit.demo"]
    prefix = subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)
    plan = {
        "schema": "agent-eval/matrix/v1",
        "trials": 2,
        "fixtures": [
            {"id": "greeting", "task": "hello", "expect_stdout": ["hello"], "timeout": 2}
        ],
        "candidates": [
            {"id": mode, "command": f"{prefix} {mode} {{task}}"}
            for mode in ("success", "failure", "timeout")
        ],
    }
    matrix = evaluate_matrix(plan)
    checks = _calibration_checks(matrix)
    return {
        "schema": "agent-eval/demo/v1",
        "ok": all(checks.values()),
        "checks": checks,
        "matrix": matrix,
    }


def _calibration_checks(matrix: dict[str, Any]) -> dict[str, bool]:
    """Check each observed trial, including expected failures and timeouts."""
    cards = {
        candidate["id"]: [run["scorecard"] for case in candidate["cases"] for run in case["results"]]
        for candidate in matrix["results"]
    }
    success = cards.get("success", [])
    failure = cards.get("failure", [])
    timeout = cards.get("timeout", [])
    return {
        "success": len(success) == 2 and all(
            card["ok"] and card["exit_code"] == 0 and not card["timed_out"]
            and "hello" in card["stdout"] for card in success
        ),
        "failure": len(failure) == 2 and all(
            not card["ok"] and card["exit_code"] == 3 and not card["timed_out"]
            and "wrong answer" in card["stdout"] for card in failure
        ),
        "timeout": len(timeout) == 2 and all(
            not card["ok"] and card["timed_out"] and card["exit_code"] is None
            for card in timeout
        ),
        "ranking": bool(matrix["ranking"]) and matrix["ranking"][0]["candidate"] == "success",
        "mixed_results": not matrix["ok"],
    }


def format_demo_report(report: dict[str, Any]) -> str:
    """Summarize observations while keeping the full scorecards available as JSON."""
    lines = ["Synthetic evaluation calibration"]
    for candidate in report["matrix"]["results"]:
        cards = [run["scorecard"] for case in candidate["cases"] for run in case["results"]]
        timed_out = sum(bool(card["timed_out"]) for card in cards)
        failed = len(cards) - candidate["passed"] - timed_out
        lines.append(
            f"  {candidate['id']}: {candidate['passed']} passed, "
            f"{failed} failed, {timed_out} timed out"
        )
    lines.append(f"Calibration: {'PASS' if report['ok'] else 'FAIL'}")
    if not report["ok"]:
        lines.append("Failed checks: " + ", ".join(
            name for name, ok in report["checks"].items() if not ok
        ))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: python -m agent_eval_kit.demo MODE TASK")
    raise SystemExit(_simulate(sys.argv[1], sys.argv[2]))
