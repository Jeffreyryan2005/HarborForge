"""Unit tests for multi-language adapters and cartography."""

from pathlib import Path

from harborforge.adapters import (
    CppCMakeAdapter,
    PythonPytestAdapter,
    TypeScriptVitestAdapter,
    detect_adapter,
)
from harborforge.analyzer.cartographer import analyze_repository
from harborforge.models import Language, TestRunner


def test_detect_adapters_on_cached_starter_repos() -> None:
    cache = Path(".cache_repos")
    if (cache / "click").is_dir():
        assert isinstance(detect_adapter(cache / "click"), PythonPytestAdapter)
    if (cache / "zod").is_dir():
        assert isinstance(detect_adapter(cache / "zod"), TypeScriptVitestAdapter)
    if (cache / "jsoncpp").is_dir():
        assert isinstance(detect_adapter(cache / "jsoncpp"), CppCMakeAdapter)


def test_cartography_click_zod_jsoncpp() -> None:
    cache = Path(".cache_repos")
    if (cache / "click").is_dir():
        _, _, cart = analyze_repository(str(cache / "click"), cache, verify_baseline=False)
        assert cart.language == Language.PYTHON
        assert cart.test_runner == TestRunner.PYTEST
        assert len(cart.base_commit) == 40
        assert any(m.rel_path == "src/click/core.py" for m in cart.modules)
        assert len(cart.baseline_test_node_ids) > 100

    if (cache / "zod").is_dir():
        _, _, cart_z = analyze_repository(str(cache / "zod"), cache, verify_baseline=False)
        assert cart_z.language == Language.TYPESCRIPT
        assert cart_z.test_runner == TestRunner.VITEST
        assert len(cart_z.base_commit) == 40
        assert len(cart_z.modules) > 10

    if (cache / "jsoncpp").is_dir():
        _, _, cart_j = analyze_repository(str(cache / "jsoncpp"), cache, verify_baseline=False)
        assert cart_j.language == Language.CPP
        assert cart_j.test_runner == TestRunner.CTEST
        assert len(cart_j.base_commit) == 40
        assert any("json_value.cpp" in m.rel_path for m in cart_j.modules)
