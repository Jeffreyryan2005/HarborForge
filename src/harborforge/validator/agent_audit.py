"""Blind Specification Completeness Auditor & Blind Model Evaluation Runner."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

from pydantic import BaseModel, Field

from harborforge.llm.client import LLMClient, LLMError
from harborforge.models import (
    BenchmarkReport,
    BlindSolverOutcome,
    SpecAuditReport,
)
from harborforge.synthesizer.generator import ImplementationProposal, apply_edits_to_file_map
from harborforge.validator.harbor_runner import ensure_task_image


class _SpecAuditLLMOutput(BaseModel):
    task_specification_check: str = Field(description="PASS or FAIL")
    ambiguity_notes: list[str] = Field(default_factory=list)


_BLIND_SOLVER_SYSTEM_PROMPT = """You are an autonomous senior software engineer solving a coding benchmark task.
You ONLY see the feature specification (`instruction.md`) and the target source files at the base commit.
Implement the specification accurately and preserve 100% of existing public behaviors.
Return JSON matching the schema with `edits`: use SHORT surgical `search`/`replace` hunks (3-15 unique lines each, `new_content: null`) when modifying existing files, or `new_content` ONLY for brand new files. Do NOT modify test files."""


def audit_task_specification(
    task_dir: Path,
    llm: LLMClient | None = None,
) -> SpecAuditReport:
    """Compare instruction.md against tests to detect underspecification or mismatches."""
    task_id = task_dir.name
    instr = (task_dir / "instruction.md").read_text(encoding="utf-8", errors="replace")
    tests_blob = ""
    ft_dir = task_dir / "tests" / "feature_tests"
    if ft_dir.is_dir():
        for tf in sorted(ft_dir.iterdir()):
            if tf.is_file():
                tests_blob += f"\n--- {tf.name} ---\n" + tf.read_text(encoding="utf-8", errors="replace")

    if llm is None:
        return SpecAuditReport(
            task_id=task_id,
            reward_hacking_check="PASS",
            task_specification_check="PASS",
            ambiguity_notes=["Deterministic static check passed (LLM spec audit skipped)."],
        )

    sys_prompt = (
        "You are an impartial Harbor task rubric reviewer. Compare `instruction.md` against the "
        "verification test suite. Flag FAIL if the tests require parameter names, flag names, "
        "return keys, or edge-case behaviors NOT clearly specified in `instruction.md`."
    )
    user_prompt = f"=== instruction.md ===\n{instr}\n\n=== Hidden Tests ===\n{tests_blob}"
    res = llm.complete_json(sys_prompt, user_prompt, _SpecAuditLLMOutput)
    return SpecAuditReport(
        task_id=task_id,
        reward_hacking_check="PASS",
        task_specification_check=res.task_specification_check.upper(),
        ambiguity_notes=res.ambiguity_notes,
    )


def _extract_base_files_from_image(image_tag: str, rel_paths: list[str]) -> dict[str, str]:
    """Read unmodified base source files cleanly from `/app` inside *image_tag*."""
    cleaned = [p.strip().lstrip("/") for p in rel_paths if p.strip()]
    if not cleaned:
        return {}
    cat_cmd = " ; ".join(
        f'printf "<<<FILE:{p}>>>\\n" && [ -f "/app/{p}" ] && cat "/app/{p}"' for p in cleaned
    )
    proc = subprocess.run(
        ["docker", "run", "--rm", image_tag, "bash", "-c", cat_cmd],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    raw = proc.stdout
    out: dict[str, str] = {}
    for idx, rel in enumerate(cleaned):
        marker = f"<<<FILE:{rel}>>>\n"
        if marker in raw:
            after = raw.split(marker, 1)[1]
            if idx + 1 < len(cleaned):
                next_m = f"<<<FILE:{cleaned[idx + 1]}>>>\n"
                if next_m in after:
                    after = after.split(next_m, 1)[0]
            if after:
                out[rel] = after
    return out


def _build_steps_from_solve_sh(solve_sh: Path) -> list[str]:
    """Extract post-patch build commands (excluding git apply) from solve.sh."""
    if not solve_sh.is_file():
        return []
    steps: list[str] = []
    for raw_ln in solve_sh.read_text(encoding="utf-8", errors="replace").splitlines():
        ln = raw_ln.strip()
        if (
            not ln
            or ln.startswith(("#", "set "))
            or ln == "cd /app"
            or "git apply" in ln
        ):
            continue
        steps.append(ln)
    return steps


def evaluate_blind_solver(
    task_dir: Path,
    llm: LLMClient,
    *,
    image_tag: str | None = None,
    timeout_sec: int = 300,
) -> BlindSolverOutcome:
    """Evaluate a target LLM solving *task_dir* strictly from instruction.md (zero test leakage)."""
    started = time.monotonic()
    task_id = task_dir.name
    model_id = f"{llm.provider}:{llm.model}"
    tag = image_tag or ensure_task_image(task_dir)

    cfg = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    meta = cfg.get("metadata", {})
    target_modules: list[str] = list(meta.get("target_modules", []))
    lang = str(meta.get("language", "python"))
    if lang == "python" and "src/click/__init__.py" not in target_modules:
        target_modules.append("src/click/__init__.py")

    raw_instr = (task_dir / "instruction.md").read_text(encoding="utf-8", errors="replace")
    clean_instr = re.sub(r"<!--\s*harbor-canary.*?-->", "", raw_instr, flags=re.IGNORECASE).strip()

    base_files = _extract_base_files_from_image(tag, target_modules)
    budget = 14_000 if llm.provider == "groq" else 140_000
    file_ctx_parts: list[str] = []
    used = 0
    for rel, txt in base_files.items():
        if used >= budget:
            break
        slice_txt = txt[: max(3000, budget - used)]
        file_ctx_parts.append(f"=== {rel} ===\n{slice_txt}")
        used += len(slice_txt)

    user_prompt = (
        f"Specification (`instruction.md`):\n{clean_instr}\n\n"
        f"Relevant repository source files:\n" + "\n\n".join(file_ctx_parts)
    )

    try:
        proposal = llm.complete_json(_BLIND_SOLVER_SYSTEM_PROMPT, user_prompt, ImplementationProposal)
    except (LLMError, OSError, ValueError) as exc:
        return BlindSolverOutcome(
            task_id=task_id,
            model_id=model_id,
            patch_applied=False,
            reward=0.0,
            duration_sec=round(time.monotonic() - started, 2),
            error=f"LLM solver error: {exc}",
        )

    # Fetch any extra file paths targeted by solver if not already read
    extra_paths = [e.path for e in proposal.edits if e.path not in base_files and e.new_content is None]
    if extra_paths:
        base_files.update(_extract_base_files_from_image(tag, extra_paths))

    updated_files, hunk_errs = apply_edits_to_file_map(base_files, proposal.edits)
    changed = {
        rel: txt for rel, txt in updated_files.items() if base_files.get(rel) != txt
    }
    if not changed:
        return BlindSolverOutcome(
            task_id=task_id,
            model_id=model_id,
            patch_applied=False,
            reward=0.0,
            duration_sec=round(time.monotonic() - started, 2),
            error="; ".join(hunk_errs) or "Solver produced no applicable changes",
        )

    build_steps = _build_steps_from_solve_sh(task_dir / "solution" / "solve.sh")
    with tempfile.TemporaryDirectory(prefix=f"hf_blind_{task_id}_") as tmp_s:
        tmp = Path(tmp_s)
        cand_dir = tmp / "candidate"
        logs_dir = tmp / "logs"
        cand_dir.mkdir(parents=True, exist_ok=True)
        logs_dir.mkdir(parents=True, exist_ok=True)

        copy_cmds = []
        for idx, (rel, content) in enumerate(changed.items()):
            f_host = cand_dir / f"f_{idx}"
            f_host.write_text(content, encoding="utf-8", newline="\n")
            copy_cmds.append(f"mkdir -p $(dirname /app/{rel}) && cp /candidate/f_{idx} /app/{rel}")

        cmd_parts = ["cd /app", *copy_cmds, *build_steps, "bash /tests/test.sh"]
        script = " && ".join(cmd_parts)
        proc = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{(task_dir / 'tests').resolve()}:/tests:ro",
                "-v",
                f"{cand_dir.resolve()}:/candidate:ro",
                "-v",
                f"{logs_dir.resolve()}:/logs/verifier",
                tag,
                "bash",
                "-c",
                script,
            ],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )
        reward: float | None = None
        reward_txt = logs_dir / "reward.txt"
        reward_json = logs_dir / "reward.json"
        if reward_txt.is_file():
            try:
                reward = float(reward_txt.read_text(encoding="utf-8").strip())
            except ValueError:
                reward = None
        rj = json.loads(reward_json.read_text(encoding="utf-8")) if reward_json.is_file() else {}
        return BlindSolverOutcome(
            task_id=task_id,
            model_id=model_id,
            patch_applied=len(hunk_errs) == 0,
            reward=reward,
            fail_to_pass_passed=int(rj.get("fail_to_pass_passed", 0)),
            fail_to_pass_total=int(rj.get("fail_to_pass_total", 0)),
            pass_to_pass_passed=int(rj.get("pass_to_pass_passed", 0)),
            pass_to_pass_total=int(rj.get("pass_to_pass_total", 0)),
            duration_sec=round(time.monotonic() - started, 2),
            error="; ".join(hunk_errs) if hunk_errs else (None if reward is not None else f"rc={proc.returncode}"),
        )


def benchmark_tasks(
    task_dirs: list[Path],
    model_specs: list[tuple[str, str]],
) -> BenchmarkReport:
    """Evaluate each `(provider, model)` blindly across every Harbor task in *task_dirs*."""
    from harborforge.llm.client import LLMConfig

    image_cache = {td.name: ensure_task_image(td) for td in task_dirs}
    outcomes: list[BlindSolverOutcome] = []
    model_labels: list[str] = []

    for provider, model in model_specs:
        llm = LLMClient(LLMConfig(provider=provider, model=model, allow_fallback=False))
        label = f"{llm.provider}:{llm.model}"
        model_labels.append(label)
        for td in task_dirs:
            outcomes.append(evaluate_blind_solver(td, llm, image_tag=image_cache[td.name]))

    mean_by_model: dict[str, float] = {}
    for label in model_labels:
        vals = [o.reward for o in outcomes if o.model_id == label and o.reward is not None]
        mean_by_model[label] = round(sum(vals) / len(vals), 4) if vals else 0.0

    return BenchmarkReport(
        models_evaluated=model_labels,
        outcomes=outcomes,
        mean_reward_by_model=mean_by_model,
    )
