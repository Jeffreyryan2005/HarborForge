"""Static Harbor v0.25.x compliance, leak detection, and anti-bugfix auditing."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from harbor.lint import lint_task

from harborforge.models import StaticAuditResult

_LEAK_PATTERNS = [
    (r"/solution/", "References hidden /solution/ path"),
    (r"\bsolve\.sh\b", "References solution script solve.sh"),
    (r"\bpatch\.diff\b", "References patch.diff"),
    (r"/tests/", "References hidden /tests/ path"),
    (r"\bfail_to_pass\.json\b", "References fail_to_pass.json"),
    (r"\bpass_to_pass\.json\b", "References pass_to_pass.json"),
    (r"/logs/verifier/reward", "References verifier reward output path"),
]

_BUGFIX_TITLE_RE = re.compile(r"^\s*(fix|bugfix|hotfix|repair|resolve crash|patch bug)\b", re.IGNORECASE)


def audit_task_package(task_dir: Path) -> StaticAuditResult:
    """Run Harbor linter + Innodata anti-contamination and feature-scope checks."""
    findings = lint_task(task_dir)
    finding_dicts = [f.model_dump(mode="json") for f in findings]
    harbor_lint_passed = len(findings) == 0

    instr_path = task_dir / "instruction.md"
    instr_text = instr_path.read_text(encoding="utf-8", errors="replace") if instr_path.is_file() else ""
    canary_present = "harbor-canary GUID" in instr_text

    leak_findings = [
        msg for pat, msg in _LEAK_PATTERNS if re.search(pat, instr_text, flags=re.IGNORECASE)
    ]

    toml_path = task_dir / "task.toml"
    base_commit_valid = False
    task_type = ""
    if toml_path.is_file():
        cfg = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        meta = cfg.get("metadata", {})
        commit = str(meta.get("base_commit", cfg.get("base_commit", "")))
        base_commit_valid = bool(re.fullmatch(r"[0-9a-fA-F]{40}", commit))
        task_type = str(meta.get("task_type", ""))

    patch_path = task_dir / "solution" / "patch.diff"
    patch_touches_only_src = True
    if patch_path.is_file():
        for line in patch_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith(("+++ b/", "--- a/")):
                rel = line[6:].strip()
                if rel != "/dev/null" and (rel.startswith("tests/") or "/tests/" in rel):
                    patch_touches_only_src = False

    first_heading = next((ln for ln in instr_text.splitlines() if ln.strip().startswith("#")), "")
    is_feature_not_bugfix = (task_type != "bug_fix") and not bool(_BUGFIX_TITLE_RE.match(first_heading.lstrip("# ")))

    passed = (
        harbor_lint_passed
        and canary_present
        and base_commit_valid
        and not leak_findings
        and patch_touches_only_src
        and is_feature_not_bugfix
    )

    return StaticAuditResult(
        harbor_lint_passed=harbor_lint_passed,
        harbor_lint_findings=finding_dicts,
        canary_present=canary_present,
        base_commit_valid=base_commit_valid,
        instruction_leak_free=not leak_findings,
        leak_findings=leak_findings,
        patch_touches_only_src=patch_touches_only_src,
        is_feature_not_bugfix=is_feature_not_bugfix,
        passed=passed,
    )
