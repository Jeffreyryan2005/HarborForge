"""Smoke tests for FastAPI dashboard server."""

from pathlib import Path

from fastapi.testclient import TestClient

from harborforge.adapters.python_pytest import PythonPytestAdapter
from harborforge.dashboard.server import create_app
from harborforge.models import (
    FeatureBlueprint,
    Language,
    RepoCartography,
    SynthesizedTask,
    TestRunner,
    VariationDimension,
)
from harborforge.synthesizer.packager import write_harbor_task_package


def test_dashboard_endpoints(tmp_path: Path) -> None:
    tasks_dir = tmp_path / "tasks"
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()

    cart = RepoCartography(
        repo_url="https://github.com/pallets/click",
        repo_slug="pallets/click",
        base_commit="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
        language=Language.PYTHON,
        test_runner=TestRunner.PYTEST,
    )
    bp = FeatureBlueprint(
        task_id="demo-task",
        title="Demo",
        dimension=VariationDimension.TYPE_COERCION,
        target_modules=["src/click/types.py"],
        summary="Demo task",
        public_api_additions=["NewType"],
        behavioral_rules=["R1", "R2"],
        edge_cases=["E1", "E2"],
    )
    synth = SynthesizedTask(
        blueprint=bp,
        instruction_md="# Demo\nSpecify behavior.",
        patch_diff="",
        feature_test_filename="test_demo.py",
        feature_test_code="def test_x(): pass\n",
        fail_to_pass_ids=["tests/test_demo.py::test_x"],
        pass_to_pass_ids=["tests/test_basic.py::test_one"],
    )
    write_harbor_task_package(tasks_dir, cart, PythonPytestAdapter(), synth)

    client = TestClient(create_app(tasks_dir=tasks_dir, reports_dir=reports_dir))
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "HarborForge" in r_home.text

    r_ov = client.get("/api/overview").json()
    assert r_ov["tasks_count"] == 1

    r_det = client.get("/api/tasks/demo-task").json()
    assert r_det["task_id"] == "demo-task"
    assert "Specify behavior." in r_det["instruction_md"]
