"""FastAPI web server powering the HarborForge Task Inspector & Validation Dashboard."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"


def create_app(
    tasks_dir: Path = Path("generated_tasks"),
    reports_dir: Path = Path("reports"),
) -> FastAPI:
    """Create the FastAPI application serving task inspection and validation evidence."""
    app = FastAPI(title="HarborForge Dashboard", version="0.1.0")
    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/overview")
    def overview() -> dict[str, Any]:
        tasks = _list_tasks(tasks_dir)
        val_path = reports_dir / "validation_matrix.json"
        validations = json.loads(val_path.read_text(encoding="utf-8")) if val_path.is_file() else []
        bench_path = reports_dir / "benchmark_results.json"
        benchmark = json.loads(bench_path.read_text(encoding="utf-8")) if bench_path.is_file() else None
        cart_files = sorted(reports_dir.glob("cartography*.json"))
        cartographies = [
            json.loads(p.read_text(encoding="utf-8"))
            for p in cart_files
        ]
        return {
            "tasks_count": len(tasks),
            "tasks": tasks,
            "validations": validations,
            "benchmark": benchmark,
            "cartographies": cartographies,
        }

    @app.get("/api/benchmarks")
    def benchmarks() -> dict[str, Any]:
        bench_path = reports_dir / "benchmark_results.json"
        return json.loads(bench_path.read_text(encoding="utf-8")) if bench_path.is_file() else {}

    @app.get("/api/tasks/{task_id}")
    def task_detail(task_id: str) -> dict[str, Any]:
        task_path = (tasks_dir / task_id).resolve()
        if not task_path.is_relative_to(tasks_dir.resolve()) or not task_path.is_dir():
            raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found")

        def _read(rel: str) -> str:
            p = task_path / rel
            return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""

        feature_tests: dict[str, str] = {}
        ft_dir = task_path / "tests" / "feature_tests"
        if ft_dir.is_dir():
            for f in sorted(ft_dir.iterdir()):
                if f.is_file():
                    feature_tests[f.name] = f.read_text(encoding="utf-8", errors="replace")

        return {
            "task_id": task_id,
            "task_toml": _read("task.toml"),
            "instruction_md": _read("instruction.md"),
            "dockerfile": _read("environment/Dockerfile"),
            "patch_diff": _read("solution/patch.diff"),
            "solve_sh": _read("solution/solve.sh"),
            "test_sh": _read("tests/test.sh"),
            "fail_to_pass": json.loads(_read("tests/fail_to_pass.json") or "[]"),
            "pass_to_pass_count": len(json.loads(_read("tests/pass_to_pass.json") or "[]")),
            "feature_tests": feature_tests,
        }

    return app


def _list_tasks(tasks_dir: Path) -> list[dict[str, Any]]:
    if not tasks_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(tasks_dir.iterdir()):
        toml_p = p / "task.toml"
        if not p.is_dir() or not toml_p.is_file():
            continue
        cfg = tomllib.loads(toml_p.read_text(encoding="utf-8"))
        meta = cfg.get("metadata", {})
        task_sec = cfg.get("task", {})
        out.append(
            {
                "task_id": p.name,
                "name": task_sec.get("name", p.name),
                "description": task_sec.get("description", ""),
                "dimension": meta.get("dimension", ""),
                "difficulty": meta.get("difficulty", ""),
                "base_commit": meta.get("base_commit", ""),
                "repository": meta.get("repository", ""),
                "language": meta.get("language", ""),
            }
        )
    return out
