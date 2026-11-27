"""Run pytest and record exact nodeid outcomes without external plugin dependencies."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest


class _NodeIdCollector:
    def __init__(self) -> None:
        self.outcomes: dict[str, str] = {}

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        nodeid = report.nodeid
        if report.when == "setup":
            if report.failed:
                self.outcomes[nodeid] = "error"
            elif report.skipped and nodeid not in self.outcomes:
                self.outcomes[nodeid] = "skipped"
        elif report.when == "call":
            if report.failed:
                self.outcomes[nodeid] = "failed"
            elif report.skipped:
                self.outcomes[nodeid] = "skipped"
            elif report.passed:
                self.outcomes[nodeid] = "passed"
        elif report.when == "teardown" and report.failed:
            self.outcomes[nodeid] = "error"


def main() -> int:
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/logs/verifier/pytest_results.json")
    targets = sys.argv[2:] or ["tests"]
    collector = _NodeIdCollector()
    exit_code = pytest.main(["-q", "--tb=short", *targets], plugins=[collector])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"exit_code": int(exit_code), "results": collector.outcomes}, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
