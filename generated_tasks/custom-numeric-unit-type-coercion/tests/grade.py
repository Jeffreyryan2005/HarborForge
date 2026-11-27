"""Shared HarborForge verifier grader implementing Innodata reward rules."""
from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def _write_outputs(
    reward: float,
    f2p_passed: int,
    f2p_total: int,
    p2p_passed: int,
    p2p_total: int,
    details: dict,
) -> None:
    out_dir = Path("/logs/verifier")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "reward.txt").write_text(f"{reward}\n", encoding="utf-8")
    # Harbor 0.25.x requires reward.json values to be finite numbers only.
    (out_dir / "reward.json").write_text(
        json.dumps(
            {
                "reward": float(reward),
                "fail_to_pass_passed": int(f2p_passed),
                "fail_to_pass_total": int(f2p_total),
                "pass_to_pass_passed": int(p2p_passed),
                "pass_to_pass_total": int(p2p_total),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (out_dir / "details.json").write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")


def _match_node_statuses(tid: str, results: dict[str, str]) -> list[str]:
    if tid in results:
        return [results[tid]]
    prefix = f"{tid}["
    matched = [st for key, st in results.items() if key.startswith(prefix)]
    if matched:
        return matched
    # Suffix fallback for tests addressed without directory prefix
    suffix = f"::{tid}"
    return [st for key, st in results.items() if key.endswith(suffix)]


def _is_feature_node(nodeid: str, f2p_ids: list[str]) -> bool:
    for tid in f2p_ids:
        if nodeid == tid or nodeid.startswith(f"{tid}["):
            return True
    return False


def _compute_reward(
    f2p_ids: list[str],
    p2p_ids: list[str],
    results: dict[str, str],
) -> tuple[float, int, int, int, int, dict]:
    p2p_failed = []
    p2p_passed = 0
    for tid in p2p_ids:
        statuses = _match_node_statuses(tid, results)
        if statuses and all(st in ("passed", "skipped") for st in statuses):
            p2p_passed += 1
        else:
            p2p_failed.append({"id": tid, "statuses": statuses or ["missing"]})

    extra_reg_failed = [
        {"id": tid, "status": st}
        for tid, st in results.items()
        if not _is_feature_node(tid, f2p_ids) and st in ("failed", "error")
    ]

    f2p_passed = 0
    f2p_failed = []
    for tid in f2p_ids:
        statuses = _match_node_statuses(tid, results)
        if statuses and all(st == "passed" for st in statuses):
            f2p_passed += 1
        else:
            f2p_failed.append({"id": tid, "statuses": statuses or ["missing"]})

    f2p_total = len(f2p_ids)
    p2p_total = len(p2p_ids)

    if p2p_total == 0 or not results or p2p_failed or extra_reg_failed:
        reward = 0.0
    elif f2p_total > 0 and f2p_passed == f2p_total:
        reward = 1.0
    elif f2p_total > 0:
        reward = round(f2p_passed / f2p_total, 6)
    else:
        reward = 0.0

    details = {
        "reward": reward,
        "fail_to_pass_total": f2p_total,
        "fail_to_pass_passed": f2p_passed,
        "fail_to_pass_failed": f2p_failed,
        "pass_to_pass_total": p2p_total,
        "pass_to_pass_passed": p2p_passed,
        "pass_to_pass_failed": p2p_failed[:25],
        "extra_regression_failures": extra_reg_failed[:25],
        "observed_tests": len(results),
    }
    return reward, f2p_passed, f2p_total, p2p_passed, p2p_total, details


def _parse_junit(junit_path: Path) -> dict[str, str]:
    tree = ET.parse(junit_path)
    results: dict[str, str] = {}
    for tc in tree.getroot().iter("testcase"):
        classname = tc.attrib.get("classname", "")
        name = tc.attrib.get("name", "")
        key = f"{classname}::{name}" if classname else name
        status = "passed"
        if tc.find("failure") is not None:
            status = "failed"
        elif tc.find("error") is not None:
            status = "error"
        elif tc.find("skipped") is not None:
            status = "skipped"
        results[key] = status
    return results


def _parse_vitest_json(json_path: Path) -> dict[str, str]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    results: dict[str, str] = {}
    for suite in data.get("testResults", []):
        suite_name = suite.get("name", "")
        rel = suite_name.split("/app/", 1)[-1] if "/app/" in suite_name else suite_name
        for assertion in suite.get("assertionResults", []):
            title = assertion.get("fullName") or assertion.get("title", "")
            status = assertion.get("status", "failed")
            if status not in ("passed", "failed", "skipped"):
                status = "failed"
            results[f"{rel}::{title}"] = status
            results.setdefault(title, status)
    return results


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "pytest_json"
    report_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("/logs/verifier/pytest_results.json")
    f2p_path = Path("/tests/fail_to_pass.json")
    p2p_path = Path("/tests/pass_to_pass.json")

    f2p_ids = json.loads(f2p_path.read_text(encoding="utf-8")) if f2p_path.exists() else []
    p2p_ids = json.loads(p2p_path.read_text(encoding="utf-8")) if p2p_path.exists() else []

    if not report_path.exists():
        _write_outputs(0.0, 0, len(f2p_ids), 0, len(p2p_ids), {"error": f"Missing report: {report_path}"})
        return 0

    try:
        if mode == "pytest_json":
            results = json.loads(report_path.read_text(encoding="utf-8")).get("results", {})
        elif mode == "vitest":
            results = _parse_vitest_json(report_path)
        else:
            results = _parse_junit(report_path)
    except Exception as exc:
        _write_outputs(0.0, 0, len(f2p_ids), 0, len(p2p_ids), {"error": str(exc)})
        return 0

    reward, f2p_p, f2p_t, p2p_p, p2p_t, details = _compute_reward(f2p_ids, p2p_ids, results)
    _write_outputs(reward, f2p_p, f2p_t, p2p_p, p2p_t, details)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
