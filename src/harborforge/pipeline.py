"""End-to-end HarborForge Task Factory orchestrator & validation suite."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from harborforge.analyzer.cartographer import analyze_repository
from harborforge.llm.client import LLMClient, LLMConfig
from harborforge.models import (
    FactoryRunReport,
    RepoCartography,
    TaskValidationReport,
)
from harborforge.planner.variation import (
    check_upstream_duplication,
    compute_pairwise_diversity,
    plan_orthogonal_tasks,
)
from harborforge.synthesizer.generator import synthesize_task
from harborforge.synthesizer.packager import write_harbor_task_package
from harborforge.validator.agent_audit import audit_task_specification
from harborforge.validator.harbor_runner import ensure_task_image, run_harbor_trial
from harborforge.validator.mutation import run_docker_mutation_suite
from harborforge.validator.static_audit import audit_task_package


def validate_task_dir(
    task_dir: Path,
    trials_out_dir: Path,
    *,
    run_docker: bool = True,
    run_mutations: bool = True,
    llm: LLMClient | None = None,
) -> TaskValidationReport:
    """Execute complete Harbor validation matrix + mutation testing + spec audit on *task_dir*."""
    import tomllib

    cfg = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    meta = cfg.get("metadata", {})
    base_commit = str(meta.get("base_commit", ""))
    dimension = str(meta.get("dimension", "unknown"))

    static_audit = audit_task_package(task_dir)

    if run_docker:
        nop_run = run_harbor_trial(task_dir, "nop", trials_out_dir / task_dir.name / "nop")
        oracle_run = run_harbor_trial(task_dir, "oracle", trials_out_dir / task_dir.name / "oracle")
    else:
        from harborforge.models import HarborRunOutcome

        nop_run = HarborRunOutcome(agent="nop", reward=None, error="Docker skipped")
        oracle_run = HarborRunOutcome(agent="oracle", reward=None, error="Docker skipped")

    mutation_report = None
    if run_docker and run_mutations and oracle_run.reward == 1.0:
        tag = ensure_task_image(task_dir)
        mutation_report = run_docker_mutation_suite(task_dir, tag)

    spec_audit = audit_task_specification(task_dir, llm=llm)

    valid_matrix = (
        static_audit.passed
        and nop_run.reward == 0.0
        and oracle_run.reward == 1.0
        and (mutation_report is None or mutation_report.kill_rate >= 0.75)
    )

    report = TaskValidationReport(
        task_id=task_dir.name,
        task_dir=str(task_dir.resolve()),
        dimension=dimension,
        base_commit=base_commit,
        static_audit=static_audit,
        nop_run=nop_run,
        oracle_run=oracle_run,
        mutation_report=mutation_report,
        spec_audit=spec_audit,
        valid_matrix=valid_matrix,
    )
    return report


def run_factory_pipeline(
    repo_source: str,
    out_dir: Path,
    *,
    ref: str | None = None,
    count: int = 5,
    cache_dir: Path = Path(".cache_repos"),
    trials_dir: Path = Path("jobs"),
    reports_dir: Path = Path("reports"),
    llm_config: LLMConfig | None = None,
    verify_baseline: bool = True,
    run_docker: bool = True,
    run_mutations: bool = True,
    separate_verifier: bool = True,
) -> FactoryRunReport:
    """Execute the full HarborForge factory: analyze -> plan -> synthesize -> package -> validate."""
    run_id = uuid.uuid4().hex[:8]
    out_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    repo_dir, adapter, cartography = analyze_repository(
        repo_source,
        cache_dir,
        ref=ref,
        verify_baseline=verify_baseline,
    )
    (reports_dir / f"cartography_{cartography.repo_slug.replace('/', '_')}.json").write_text(
        cartography.model_dump_json(indent=2),
        encoding="utf-8",
    )

    llm = LLMClient(llm_config)
    print(f"[harborforge] Analyzing complete ({len(cartography.modules)} modules). Planning {count} orthogonal tasks via {llm.provider}:{llm.model}...", flush=True)
    blueprints = plan_orthogonal_tasks(cartography, repo_dir, llm, count=count)
    diversity = compute_pairwise_diversity(blueprints)
    print(f"[harborforge] Planned {len(blueprints)} blueprints (diversity={diversity:.3f}).", flush=True)

    task_reports: list[TaskValidationReport] = []
    for idx, bp in enumerate(blueprints, 1):
        print(f"[harborforge] [{idx}/{len(blueprints)}] Synthesizing {bp.task_id} ({bp.dimension.value})...", flush=True)
        collisions = check_upstream_duplication(bp, cartography)
        if collisions:
            bp.rationale += f" [Note: avoided collisions with {collisions}]"
        synthesized = synthesize_task(bp, cartography, adapter, repo_dir, llm)
        if not synthesized.preflight_passed:
            print(f"[harborforge] [{idx}/{len(blueprints)}] Preflight did not converge for {bp.task_id}; running fresh re-synthesis...", flush=True)
            synthesized = synthesize_task(bp, cartography, adapter, repo_dir, llm)
        print(f"[harborforge] [{idx}/{len(blueprints)}] Packaging {bp.task_id} (repairs={synthesized.repair_attempts}, preflight={synthesized.preflight_passed})...", flush=True)
        task_dir = write_harbor_task_package(
            out_dir,
            cartography,
            adapter,
            synthesized,
            separate_verifier=separate_verifier,
        )
        print(f"[harborforge] [{idx}/{len(blueprints)}] Validating {bp.task_id} in Harbor + Docker...", flush=True)
        rep = validate_task_dir(
            task_dir,
            trials_dir,
            run_docker=run_docker,
            run_mutations=run_mutations,
            llm=llm,
        )
        task_reports.append(rep)

    validated = sum(1 for r in task_reports if r.valid_matrix)
    summary = FactoryRunReport(
        run_id=run_id,
        repo_url=cartography.repo_url,
        base_commit=cartography.base_commit,
        language=cartography.language,
        tasks_requested=count,
        tasks_generated=len(task_reports),
        tasks_validated=validated,
        pairwise_diversity_score=diversity,
        task_reports=task_reports,
        output_dir=str(out_dir.resolve()),
    )
    (reports_dir / f"factory_run_{run_id}.json").write_text(
        summary.model_dump_json(indent=2),
        encoding="utf-8",
    )
    (reports_dir / "latest_report.json").write_text(
        summary.model_dump_json(indent=2),
        encoding="utf-8",
    )
    (reports_dir / "validation_matrix.json").write_text(
        json.dumps([r.model_dump(mode="json") for r in task_reports], indent=2),
        encoding="utf-8",
    )
    return summary


def load_cartography(path: Path) -> RepoCartography:
    """Load a persisted RepoCartography JSON file."""
    return RepoCartography.model_validate(json.loads(path.read_text(encoding="utf-8")))
