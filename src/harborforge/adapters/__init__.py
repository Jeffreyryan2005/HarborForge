"""Adapter registry for multi-language target repository support."""

from __future__ import annotations

from pathlib import Path

from harborforge.adapters.base import RepoAdapter
from harborforge.adapters.cpp_cmake import CppCMakeAdapter
from harborforge.adapters.python_pytest import PythonPytestAdapter
from harborforge.adapters.ts_vitest import TypeScriptVitestAdapter

_ADAPTERS: list[RepoAdapter] = [
    PythonPytestAdapter(),
    TypeScriptVitestAdapter(),
    CppCMakeAdapter(),
]


def detect_adapter(repo_dir: Path) -> RepoAdapter:
    """Detect and return the appropriate RepoAdapter for *repo_dir*."""
    for adapter in _ADAPTERS:
        if adapter.detect(repo_dir):
            return adapter
    raise ValueError(
        f"Unsupported repository at {repo_dir}: expected Python (pyproject.toml/setup.py), "
        "TypeScript (package.json + vitest), or C++ (CMakeLists.txt)."
    )


__all__ = [
    "CppCMakeAdapter",
    "PythonPytestAdapter",
    "RepoAdapter",
    "TypeScriptVitestAdapter",
    "detect_adapter",
]
