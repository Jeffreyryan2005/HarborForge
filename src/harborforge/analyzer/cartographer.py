"""Repository Cartography engine combining git verification & adapter indexing."""

from __future__ import annotations

from pathlib import Path

from harborforge.adapters import RepoAdapter, detect_adapter
from harborforge.analyzer.git_ops import ensure_repo_cloned, is_working_tree_clean
from harborforge.models import RepoCartography


def analyze_repository(
    repo_source: str,
    cache_root: Path,
    ref: str | None = None,
    verify_baseline: bool = False,
) -> tuple[Path, RepoAdapter, RepoCartography]:
    """Clone/locate *repo_source* at *ref*, verify clean git state, and map architecture."""
    repo_dir, commit_sha, canonical_url = ensure_repo_cloned(repo_source, cache_root, ref=ref)
    if not is_working_tree_clean(repo_dir):
        raise RuntimeError(
            f"Target repository at {repo_dir} has uncommitted changes; "
            "Innodata rules require starting from a clean verified commit."
        )

    adapter = detect_adapter(repo_dir)
    cartography = adapter.build_cartography(
        repo_dir=repo_dir,
        repo_url=canonical_url,
        base_commit=commit_sha,
        tag_or_ref=ref or "",
    )

    if verify_baseline:
        ok, results, output = adapter.run_local_tests(repo_dir)
        cartography.baseline_passed = ok
        if results:
            if cartography.baseline_test_node_ids:
                # Filter OS-portable AST IDs to tests actually selected by repo's pytest/vitest config
                cartography.baseline_test_node_ids = [
                    tid
                    for tid in cartography.baseline_test_node_ids
                    if tid in results or any(k.startswith(f"{tid}[") for k in results)
                ]
            else:
                cartography.baseline_test_node_ids = [
                    tid for tid, st in results.items() if st == "passed"
                ]
        if not ok:
            raise RuntimeError(f"Baseline test suite failed at commit {commit_sha}:\n{output[-1500:]}")

    return repo_dir, adapter, cartography
