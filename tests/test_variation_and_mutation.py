"""Unit tests for orthogonal variation scoring, upstream collision checks, and AST mutation."""

from harborforge.models import (
    FeatureBlueprint,
    Language,
    RepoCartography,
    TestRunner,
    VariationDimension,
)
from harborforge.planner.variation import check_upstream_duplication, compute_pairwise_diversity
from harborforge.validator.mutation import generate_python_mutants


def test_pairwise_diversity_and_upstream_collision() -> None:
    bp1 = FeatureBlueprint(
        task_id="t1",
        title="Command alias suggestion hook",
        dimension=VariationDimension.ROUTING_DISPATCH,
        target_modules=["src/click/core.py"],
        summary="Adds command routing fallback.",
        public_api_additions=["Group.suggest_command"],
        behavioral_rules=["R1", "R2"],
        edge_cases=["E1", "E2"],
    )
    bp2 = FeatureBlueprint(
        task_id="t2",
        title="Structured JSON help formatter",
        dimension=VariationDimension.FORMATTING_INTROSPECTION,
        target_modules=["src/click/formatting.py"],
        summary="Exports schema metadata in JSON.",
        public_api_additions=["HelpFormatter.write_json_schema"],
        behavioral_rules=["R1", "R2"],
        edge_cases=["E1", "E2"],
    )
    score = compute_pairwise_diversity([bp1, bp2])
    assert score > 0.85

    cart = RepoCartography(
        repo_url="https://github.com/pallets/click",
        repo_slug="pallets/click",
        base_commit="a" * 40,
        language=Language.PYTHON,
        test_runner=TestRunner.PYTEST,
        existing_public_symbols=["src/click/core.py:Command"],
    )
    assert check_upstream_duplication(bp1, cart) == []
    bp_coll = bp1.model_copy(update={"public_api_additions": ["Command"]})
    assert check_upstream_duplication(bp_coll, cart) == ["Command"]


def test_python_ast_mutator_produces_distinct_mutants() -> None:
    base = "def validate(x):\n    return x\n"
    patched = (
        "def validate(x, strict=False):\n"
        "    if strict and x == 0:\n"
        "        raise ValueError('zero not allowed')\n"
        "    if x > 10:\n"
        "        return True\n"
        "    return False\n"
    )
    mutants = generate_python_mutants({"mod.py": base}, {"mod.py": patched})
    strategies = {m[1] for m in mutants}
    assert "full_revert" in strategies
    assert "condition_inversion" in strategies
    assert "error_check_removal" in strategies
    assert len(mutants) >= 3


def test_python_ast_mutator_ignores_untouched_raise_and_creates_hook_revert() -> None:
    base = (
        "class Helper:\n"
        "    def run(self):\n"
        "        return 1\n\n"
        "class Runner:\n"
        "    def run(self, cmd):\n"
        "        if cmd is None:\n"
        "            raise TypeError('missing')\n"
        "        return cmd\n"
    )
    patched = (
        "class Helper:\n"
        "    def run(self):\n"
        "        return 1\n\n"
        "class Runner:\n"
        "    def run(self, cmd, hooks=None):\n"
        "        if cmd is None:\n"
        "            raise TypeError('missing')\n"
        "        if hooks is not None:\n"
        "            hooks.append(cmd)\n"
        "        return cmd\n"
    )
    mutants = generate_python_mutants({"mod.py": base}, {"mod.py": patched})
    strategies = [m[1] for m in mutants]
    assert "error_check_removal" not in strategies
    assert "partial_hook_revert" in strategies
    assert any("Runner_run" in m[0] for m in mutants)


def test_gemini_default_priority_and_ws_hunk_fallback(monkeypatch, tmp_path) -> None:
    from harborforge.llm.client import LLMClient
    from harborforge.synthesizer.generator import (
        FileEdit,
        SearchReplaceHunk,
        apply_edits_to_file_map,
    )
    from harborforge.validator.agent_audit import _build_steps_from_solve_sh

    monkeypatch.setenv("GEMINI_API_KEY", "test-gem-key")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    client = LLMClient()
    assert client.provider == "gemini"
    assert client.model == "gemini-3.8-flash"

    updated, errs = apply_edits_to_file_map(
        {"a.py": "def f(x):   \n    return x\n"},
        [
            FileEdit(
                path="a.py",
                hunks=[SearchReplaceHunk(search="def f(x):\n    return x", replace="def f(x):\n    return x + 1")],
            )
        ],
    )
    assert errs == []
    assert "return x + 1" in updated["a.py"]

    solve = tmp_path / "solve.sh"
    solve.write_text("#!/bin/bash\nset -euo pipefail\ncd /app\ngit apply /solution/patch.diff\ncmake --build build\n", encoding="utf-8")
    assert _build_steps_from_solve_sh(solve) == ["cmake --build build"]


def test_compute_patch_diff_preserves_trailing_blank_context(tmp_path) -> None:
    import subprocess

    from harborforge.analyzer.git_ops import apply_patch, compute_patch_diff

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    f = repo / "mod.py"
    f.write_text("a = 1\nb = 2\nc = 3\n\n", encoding="utf-8", newline="\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

    f.write_text("a = 1\nb = 99\nc = 3\n\n", encoding="utf-8", newline="\n")
    diff = compute_patch_diff(repo)
    assert "\n \n" in diff or diff.endswith(" \n")

    subprocess.run(["git", "checkout", "--", "mod.py"], cwd=repo, check=True)
    apply_patch(repo, diff)
    assert "b = 99" in f.read_text(encoding="utf-8")


def test_indent_normalized_hunk_and_incremental_worktree_merge(tmp_path) -> None:
    from harborforge.synthesizer.generator import (
        FileEdit,
        SearchReplaceHunk,
        _apply_edits_to_worktree,
        apply_edits_to_file_map,
    )

    src = "class Box:\n    def get(self):\n        return 1\n"
    updated, errs = apply_edits_to_file_map(
        {"box.py": src},
        [
            FileEdit(
                path="box.py",
                hunks=[SearchReplaceHunk(search="def get(self):\n    return 1", replace="def get(self):\n    return 2")],
            )
        ],
    )
    assert errs == []
    assert "        return 2" in updated["box.py"]

    (tmp_path / "box.py").write_text(src, encoding="utf-8", newline="\n")
    e1, snap1 = _apply_edits_to_worktree(
        tmp_path,
        [FileEdit(path="box.py", hunks=[SearchReplaceHunk(search="        return 1", replace="        return 2")])],
    )
    assert e1 == []
    # Applying incremental edit with empty pending later preserves snap1
    e2, snap2 = _apply_edits_to_worktree(tmp_path, [], snap1)
    assert e2 == []
    assert "        return 2" in snap2["box.py"]
