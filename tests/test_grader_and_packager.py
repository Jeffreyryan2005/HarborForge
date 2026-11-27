"""Unit tests for reward grader math, Harbor packaging, and static linter compliance."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from harborforge.adapters.base import SHARED_GRADER_SCRIPT
from harborforge.adapters.python_pytest import PythonPytestAdapter
from harborforge.models import (
    FeatureBlueprint,
    Language,
    RepoCartography,
    SynthesizedTask,
    TestRunner,
    VariationDimension,
)
from harborforge.synthesizer.packager import write_harbor_task_package
from harborforge.validator.static_audit import audit_task_package


def _load_grader_module(tmp_path: Path):
    gp = tmp_path / "grade.py"
    gp.write_text(SHARED_GRADER_SCRIPT, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("harborforge_grade", gp)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_grader_reward_rules(tmp_path: Path) -> None:
    grader = _load_grader_module(tmp_path)
    f2p = ["tests/test_feat.py::test_a", "tests/test_feat.py::test_b", "tests/test_feat.py::test_c", "tests/test_feat.py::test_d"]
    p2p = ["tests/test_base.py::test_ok", "tests/test_base.py::test_param"]

    # 1. All pass -> 1.0
    res_all = {
        "tests/test_feat.py::test_a": "passed",
        "tests/test_feat.py::test_b": "passed",
        "tests/test_feat.py::test_c": "passed",
        "tests/test_feat.py::test_d": "passed",
        "tests/test_base.py::test_ok": "passed",
        "tests/test_base.py::test_param[x]": "passed",
        "tests/test_base.py::test_param[y]": "passed",
    }
    r, fp, ft, pp, pt, _ = grader._compute_reward(f2p, p2p, res_all)
    assert r == 1.0 and fp == 4 and ft == 4 and pp == 2 and pt == 2

    # 2. Partial feature pass -> 0.5
    res_half = dict(res_all)
    res_half["tests/test_feat.py::test_c"] = "failed"
    res_half["tests/test_feat.py::test_d"] = "failed"
    r2, fp2, *_ = grader._compute_reward(f2p, p2p, res_half)
    assert r2 == 0.5 and fp2 == 2

    # 3. Any regression failure forces 0.0 even if all feature tests pass
    res_reg = dict(res_all)
    res_reg["tests/test_base.py::test_param[y]"] = "failed"
    r3, *_ = grader._compute_reward(f2p, p2p, res_reg)
    assert r3 == 0.0

    # 4. Extra non-feature failure forces 0.0
    res_extra = dict(res_all)
    res_extra["tests/test_other.py::test_unlisted"] = "failed"
    r4, *_ = grader._compute_reward(f2p, p2p, res_extra)
    assert r4 == 0.0


def test_harbor_packager_passes_harbor_lint(tmp_path: Path) -> None:
    cart = RepoCartography(
        repo_url="https://github.com/pallets/click",
        repo_slug="pallets/click",
        base_commit="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
        tag_or_ref="8.5.1",
        language=Language.PYTHON,
        test_runner=TestRunner.PYTEST,
        license_id="BSD-3-Clause",
        build_commands=["pip install pytest==9.0.2"],
    )
    bp = FeatureBlueprint(
        task_id="click-sample-feature",
        title="Add sample feature",
        dimension=VariationDimension.ROUTING_DISPATCH,
        target_modules=["src/click/core.py"],
        summary="Adds configurable fallback command dispatch.",
        public_api_additions=["Group.fallback_command"],
        behavioral_rules=["Rule 1", "Rule 2"],
        edge_cases=["Edge 1", "Edge 2"],
    )
    synth = SynthesizedTask(
        blueprint=bp,
        instruction_md="# Feature Specification\n\nImplement fallback dispatch on `click.Group`.",
        patch_diff="--- a/src/click/core.py\n+++ b/src/click/core.py\n@@ -1 +1 @@\n",
        feature_test_filename="test_sample_feature.py",
        feature_test_code="def test_one():\n    assert True\n",
        fail_to_pass_ids=["tests/test_sample_feature.py::test_one"],
        pass_to_pass_ids=["tests/test_basic.py::test_ensure_object"],
    )
    task_dir = write_harbor_task_package(tmp_path, cart, PythonPytestAdapter(), synth)
    audit = audit_task_package(task_dir)
    assert audit.harbor_lint_passed, f"Lint findings: {audit.harbor_lint_findings}"
    assert audit.passed
    # Verify LF line endings on shell scripts
    assert b"\r\n" not in (task_dir / "tests" / "test.sh").read_bytes()
    assert b"\r\n" not in (task_dir / "solution" / "solve.sh").read_bytes()
