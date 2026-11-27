"""Harbor v0.25.x trial execution wrapper for nop, oracle, and agent runs."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from harborforge.models import HarborRunOutcome


def ensure_task_image(task_dir: Path) -> str:
    """Build (cached) Docker image for a task's environment/Dockerfile and return its tag."""
    tag = f"harborforge-{task_dir.name.lower()}:latest"
    env_dir = task_dir / "environment"
    proc = subprocess.run(
        ["docker", "build", "-q", "-t", tag, str(env_dir)],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"docker build failed for {task_dir}: {proc.stderr.strip()}")
    return tag


def _harbor_cli_prefix() -> list[str]:
    harbor_bin = shutil.which("harbor")
    if harbor_bin:
        return [harbor_bin]
    return [sys.executable, "-m", "harbor.cli.main"]


def run_harbor_trial(
    task_dir: Path,
    agent: str,
    out_dir: Path,
    *,
    model: str | None = None,
    n_attempts: int = 1,
    timeout_sec: int = 1200,
) -> HarborRunOutcome:
    """Execute `harbor run -p <task_dir> -a <agent> -k 1 -o <out_dir> --no-delete -y`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        *_harbor_cli_prefix(),
        "run",
        "-p",
        str(task_dir.resolve()),
        "-a",
        agent,
        "-k",
        str(n_attempts),
        "-o",
        str(out_dir.resolve()),
        "--no-delete",
        "-y",
    ]
    if model:
        cmd.extend(["-m", model])

    started = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )
    except subprocess.TimeoutExpired as exc:
        return HarborRunOutcome(
            agent=agent,
            reward=None,
            error=f"Harbor run timed out after {timeout_sec}s: {exc}",
            duration_sec=round(time.monotonic() - started, 2),
        )

    duration = round(time.monotonic() - started, 2)
    combined = (proc.stdout + "\n" + proc.stderr).strip()

    reward, trial_dir, details = _extract_latest_trial_outcome(out_dir, task_dir.name, agent)
    error = None if proc.returncode == 0 and reward is not None else (
        details.get("exception") or f"harbor exit={proc.returncode}"
    )

    return HarborRunOutcome(
        agent=agent,
        reward=reward,
        trial_dir=str(trial_dir) if trial_dir else "",
        stdout_tail="\n".join(combined.splitlines()[-25:]),
        error=error,
        duration_sec=duration,
        details=details,
    )


def _extract_latest_trial_outcome(
    out_dir: Path,
    task_slug: str,
    agent: str,
) -> tuple[float | None, Path | None, dict]:
    """Locate the most recent Harbor trial output and parse verifier reward & details."""
    candidates = sorted(
        out_dir.rglob("verifier/reward.txt"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if candidates:
        reward_txt = candidates[0]
        verifier_dir = reward_txt.parent
        trial_dir = verifier_dir.parent
        try:
            reward = float(reward_txt.read_text(encoding="utf-8").strip())
        except ValueError:
            reward = None
        details_path = verifier_dir / "details.json"
        details = (
            json.loads(details_path.read_text(encoding="utf-8"))
            if details_path.is_file()
            else {}
        )
        return reward, trial_dir, details

    # Fallback: inspect result.json for exception info
    res_files = sorted(
        out_dir.rglob("result.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for rf in res_files:
        try:
            data = json.loads(rf.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("exception_info"):
            return None, rf.parent, {"exception": str(data["exception_info"])}
        vr = data.get("verifier_result") or {}
        rewards = vr.get("rewards") or {}
        if "reward" in rewards:
            return float(rewards["reward"]), rf.parent, rewards

    return None, None, {}
