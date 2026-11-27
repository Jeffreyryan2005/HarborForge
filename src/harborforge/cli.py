"""Typer CLI entrypoint (`taskforge` / `harborforge`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
import uvicorn
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from harborforge.analyzer.cartographer import analyze_repository
from harborforge.llm.client import LLMClient, LLMConfig
from harborforge.pipeline import run_factory_pipeline, validate_task_dir
from harborforge.planner.variation import compute_pairwise_diversity, plan_orthogonal_tasks
from harborforge.validator.agent_audit import benchmark_tasks
from harborforge.validator.harbor_runner import ensure_task_image
from harborforge.validator.mutation import run_docker_mutation_suite

load_dotenv(Path.cwd() / ".env")
load_dotenv()
app = typer.Typer(
    name="taskforge",
    help="HarborForge: Automated, Mutation-Tested Coding Task Factory for Harbor v0.25.x",
    no_args_is_help=True,
)
console = Console()


@app.command()
def analyze(
    repo: Annotated[str, typer.Argument(help="GitHub URL or local git path.")],
    ref: Annotated[str | None, typer.Option("--ref", "-r", help="Branch, tag, or commit SHA.")] = None,
    cache_dir: Annotated[Path, typer.Option("--cache-dir", help="Clone cache dir.")] = Path(".cache_repos"),
    out: Annotated[Path, typer.Option("--out", "-o", help="Output cartography JSON path.")] = Path("reports/cartography.json"),
    verify_baseline: Annotated[bool, typer.Option("--verify-baseline/--no-verify-baseline")] = True,
) -> None:
    """Clone/verify a repository at a pinned commit and emit RepoCartography JSON."""
    _, _, cart = analyze_repository(repo, cache_dir, ref=ref, verify_baseline=verify_baseline)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(cart.model_dump_json(indent=2), encoding="utf-8")
    console.print(
        f"[green]Cartography saved to {out}[/green] | repo={cart.repo_slug} | "
        f"commit={cart.base_commit} | modules={len(cart.modules)} | baseline_tests={len(cart.baseline_test_node_ids)}"
    )


@app.command()
def plan(
    repo: Annotated[str, typer.Argument(help="GitHub URL or local git path.")],
    ref: Annotated[str | None, typer.Option("--ref", "-r")] = None,
    count: Annotated[int, typer.Option("--count", "-n")] = 5,
    provider: Annotated[str, typer.Option("--provider")] = "auto",
    model: Annotated[str | None, typer.Option("--model", "-m")] = None,
    out: Annotated[Path, typer.Option("--out", "-o")] = Path("reports/blueprints.json"),
) -> None:
    """Plan orthogonal feature-development blueprints without modifying code."""
    repo_dir, _, cart = analyze_repository(repo, Path(".cache_repos"), ref=ref, verify_baseline=False)
    llm = LLMClient(LLMConfig(provider=provider, model=model))
    bps = plan_orthogonal_tasks(cart, repo_dir, llm, count=count)
    div = compute_pairwise_diversity(bps)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"diversity_score": div, "blueprints": [b.model_dump(mode="json") for b in bps]}, indent=2),
        encoding="utf-8",
    )
    console.print(f"[green]Planned {len(bps)} blueprints (diversity={div:.3f}) -> {out}[/green]")


@app.command()
def generate(
    repo: Annotated[str, typer.Argument(help="GitHub URL or local git path.")],
    ref: Annotated[str | None, typer.Option("--ref", "-r")] = None,
    count: Annotated[int, typer.Option("--count", "-n")] = 5,
    out_dir: Annotated[Path, typer.Option("--out", "-o")] = Path("generated_tasks"),
    provider: Annotated[str, typer.Option("--provider")] = "auto",
    model: Annotated[str | None, typer.Option("--model", "-m")] = None,
    verify_baseline: Annotated[bool, typer.Option("--verify-baseline/--no-verify-baseline")] = True,
    docker: Annotated[bool, typer.Option("--docker/--no-docker")] = True,
    mutations: Annotated[bool, typer.Option("--mutations/--no-mutations")] = True,
) -> None:
    """Run the full end-to-end Coding Task Factory pipeline."""
    summary = run_factory_pipeline(
        repo,
        out_dir,
        ref=ref,
        count=count,
        llm_config=LLMConfig(provider=provider, model=model),
        verify_baseline=verify_baseline,
        run_docker=docker,
        run_mutations=mutations,
    )
    _render_summary_table(summary.task_reports)
    console.print(
        f"[bold]Run {summary.run_id}[/bold]: validated {summary.tasks_validated}/{summary.tasks_generated} "
        f"| diversity={summary.pairwise_diversity_score:.3f}"
    )


@app.command()
def validate(
    target: Annotated[Path, typer.Argument(help="Task directory or parent directory of tasks.")],
    trials_dir: Annotated[Path, typer.Option("--trials-dir", "-o")] = Path("jobs"),
    reports_dir: Annotated[Path, typer.Option("--reports-dir")] = Path("reports"),
    docker: Annotated[bool, typer.Option("--docker/--no-docker")] = True,
    mutations: Annotated[bool, typer.Option("--mutations/--no-mutations")] = True,
) -> None:
    """Validate one Harbor task package or an entire directory of task packages."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    if (target / "task.toml").is_file():
        task_dirs = [target]
    else:
        task_dirs = sorted(p for p in target.iterdir() if p.is_dir() and (p / "task.toml").is_file())

    if not task_dirs:
        raise typer.BadParameter(f"No Harbor task directories found under {target}")

    results = [
        validate_task_dir(td, trials_dir, run_docker=docker, run_mutations=mutations)
        for td in task_dirs
    ]
    _render_summary_table(results)

    out_path = reports_dir / "validation_matrix.json"
    out_path.write_text(
        json.dumps([r.model_dump(mode="json") for r in results], indent=2),
        encoding="utf-8",
    )
    console.print(f"[green]Validation evidence written to {out_path}[/green]")
    if not all(r.valid_matrix for r in results):
        raise typer.Exit(1)


@app.command()
def mutate(
    task_dir: Annotated[Path, typer.Argument(help="Harbor task directory to mutation-test.")],
) -> None:
    """Run automated AST & semantic mutation testing on a Harbor task package."""
    tag = ensure_task_image(task_dir)
    rep = run_docker_mutation_suite(task_dir, tag)
    console.print(
        f"[bold]{rep.task_id}[/bold]: killed {rep.killed_mutants}/{rep.total_mutants} "
        f"({rep.kill_rate * 100:.1f}%)"
    )
    for m in rep.mutants:
        mark = "[green]KILLED[/green]" if m.killed else "[red]SURVIVED[/red]"
        console.print(f"  {mark} {m.mutant_id} ({m.strategy}) -> reward={m.reward} | {m.description}")


@app.command()
def benchmark(
    target: Annotated[Path, typer.Argument(help="Task directory or parent directory of tasks.")],
    models: Annotated[
        list[str] | None,
        typer.Option("--model", "-m", help="Repeatable provider:model specs to benchmark blindly."),
    ] = None,
    out: Annotated[Path, typer.Option("--out", "-o")] = Path("reports/benchmark_results.json"),
) -> None:
    """Benchmark target LLMs solving Harbor tasks blindly from instruction.md alone."""
    specs_raw = models or [
        "gemini:gemini-2.5-flash",
        "gemini:gemini-3-flash-preview",
        "groq:openai/gpt-oss-120b",
    ]
    model_specs: list[tuple[str, str]] = []
    for item in specs_raw:
        if ":" not in item:
            raise typer.BadParameter(f"Expected provider:model format, got '{item}'")
        prov, mod = item.split(":", 1)
        model_specs.append((prov.strip(), mod.strip()))

    if (target / "task.toml").is_file():
        task_dirs = [target]
    else:
        task_dirs = sorted(p for p in target.iterdir() if p.is_dir() and (p / "task.toml").is_file())
    if not task_dirs:
        raise typer.BadParameter(f"No Harbor task directories found under {target}")

    rep = benchmark_tasks(task_dirs, model_specs)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rep.model_dump_json(indent=2), encoding="utf-8")

    table = Table(title="HarborForge Blind Multi-Model Evaluation")
    table.add_column("Task ID", style="cyan")
    table.add_column("Model")
    table.add_column("Applied")
    table.add_column("F2P")
    table.add_column("P2P")
    table.add_column("Reward")
    for o in rep.outcomes:
        table.add_row(
            o.task_id,
            o.model_id,
            "YES" if o.patch_applied else "NO",
            f"{o.fail_to_pass_passed}/{o.fail_to_pass_total}",
            f"{o.pass_to_pass_passed}/{o.pass_to_pass_total}",
            f"{o.reward:.2f}" if o.reward is not None else "ERR",
        )
    console.print(table)
    console.print(f"[green]Benchmark results saved to {out}[/green] | mean={rep.mean_reward_by_model}")


@app.command()
def serve(
    tasks_dir: Annotated[Path, typer.Option("--tasks-dir")] = Path("generated_tasks"),
    reports_dir: Annotated[Path, typer.Option("--reports-dir")] = Path("reports"),
    host: Annotated[str, typer.Option("--host")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port")] = 8088,
) -> None:
    """Launch the HarborForge interactive web inspection & pipeline dashboard."""
    from harborforge.dashboard.server import create_app

    web_app = create_app(tasks_dir=tasks_dir, reports_dir=reports_dir)
    console.print(f"[cyan]HarborForge Dashboard running at http://{host}:{port}[/cyan]")
    uvicorn.run(web_app, host=host, port=port, log_level="info")


def _render_summary_table(reports: list) -> None:
    table = Table(title="HarborForge Validation Matrix")
    table.add_column("Task ID", style="cyan")
    table.add_column("Dimension")
    table.add_column("Lint")
    table.add_column("nop")
    table.add_column("oracle")
    table.add_column("Mutant Kill")
    table.add_column("Status")

    for r in reports:
        lint_str = "PASS" if r.static_audit.passed else "FAIL"
        nop_str = f"{r.nop_run.reward}" if r.nop_run.reward is not None else "ERR"
        ora_str = f"{r.oracle_run.reward}" if r.oracle_run.reward is not None else "ERR"
        mut_str = (
            f"{r.mutation_report.killed_mutants}/{r.mutation_report.total_mutants} ({r.mutation_report.kill_rate*100:.0f}%)"
            if r.mutation_report
            else "N/A"
        )
        status = "[green]VALID[/green]" if r.valid_matrix else "[red]INVALID[/red]"
        table.add_row(r.task_id, r.dimension, lint_str, nop_str, ora_str, mut_str, status)

    console.print(table)
