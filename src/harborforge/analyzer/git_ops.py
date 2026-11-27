"""Git repository management, worktree isolation, and patch helpers."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class GitError(RuntimeError):
    """Raised when a git subprocess fails."""


def run_git(args: list[str], cwd: Path | None = None, check: bool = True) -> str:
    """Execute a git command and return stripped stdout."""
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and proc.returncode != 0:
        raise GitError(
            f"git {' '.join(args)} failed (rc={proc.returncode}): {proc.stderr.strip()}"
        )
    return proc.stdout.strip()


def ensure_repo_cloned(
    repo_source: str,
    cache_root: Path,
    ref: str | None = None,
) -> tuple[Path, str, str]:
    """Ensure *repo_source* (URL or local path) is cloned locally and checked out at *ref*.

    Returns (repo_dir, resolved_40char_commit, canonical_repo_url).
    """
    cache_root.mkdir(parents=True, exist_ok=True)
    source_path = Path(repo_source)

    if source_path.exists() and (source_path / ".git").exists():
        repo_dir = source_path.resolve()
        if ref:
            run_git(["checkout", ref], cwd=repo_dir)
        sha = run_git(["rev-parse", "HEAD"], cwd=repo_dir)
        remote_url = run_git(["remote", "get-url", "origin"], cwd=repo_dir, check=False)
        return repo_dir, sha, remote_url or str(repo_dir)

    slug = hashlib.sha256(repo_source.encode()).hexdigest()[:12]
    repo_name = repo_source.rstrip("/").split("/")[-1].removesuffix(".git")
    dest = cache_root / f"{repo_name}-{slug}"

    if not (dest / ".git").exists():
        clone_args = ["clone"]
        if ref and not _looks_like_sha(ref):
            clone_args.extend(["--branch", ref])
        clone_args.extend([repo_source, str(dest)])
        run_git(clone_args)

    if ref:
        run_git(["fetch", "--tags", "origin"], cwd=dest, check=False)
        run_git(["checkout", ref], cwd=dest)

    sha = run_git(["rev-parse", "HEAD"], cwd=dest)
    return dest, sha, repo_source


def _looks_like_sha(ref: str) -> bool:
    return len(ref) >= 7 and all(c in "0123456789abcdefABCDEF" for c in ref)


def is_working_tree_clean(repo_dir: Path) -> bool:
    """Return True if the git repository has no uncommitted changes."""
    status = run_git(["status", "--porcelain"], cwd=repo_dir)
    return status == ""


@contextmanager
def isolated_worktree(repo_dir: Path, commit_sha: str) -> Iterator[Path]:
    """Create a temporary detached git worktree at *commit_sha* and clean it up on exit."""
    temp_dir = Path(tempfile.mkdtemp(prefix="harborforge-wt-"))
    wt_dir = temp_dir / "repo"
    try:
        run_git(["worktree", "add", "--detach", str(wt_dir), commit_sha], cwd=repo_dir)
        yield wt_dir
    finally:
        run_git(["worktree", "remove", "--force", str(wt_dir)], cwd=repo_dir, check=False)
        shutil.rmtree(temp_dir, ignore_errors=True)


def apply_patch(repo_dir: Path, patch_text: str) -> None:
    """Apply a unified diff patch cleanly inside *repo_dir*."""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".diff", encoding="utf-8", delete=False
    ) as tmp:
        tmp.write(patch_text)
        if not patch_text.endswith("\n"):
            tmp.write("\n")
        patch_path = Path(tmp.name)

    try:
        proc = subprocess.run(
            ["git", "apply", "--whitespace=nowarn", str(patch_path)],
            cwd=str(repo_dir),
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            raise GitError(f"git apply failed: {proc.stderr.strip()}")
    finally:
        patch_path.unlink(missing_ok=True)


def compute_patch_diff(repo_dir: Path) -> str:
    """Return raw unified diff of all tracked and newly added files without altering context lines."""
    run_git(["add", "-N", "."], cwd=repo_dir)
    proc = subprocess.run(
        ["git", "diff", "--no-color"],
        cwd=str(repo_dir),
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    diff = proc.stdout.replace("\r\n", "\n")
    return diff + ("\n" if diff and not diff.endswith("\n") else "")
