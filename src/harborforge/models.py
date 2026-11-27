"""Core domain models and contracts for the HarborForge Task Factory."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class Language(StrEnum):
    """Supported target repository programming languages."""

    PYTHON = "python"
    TYPESCRIPT = "typescript"
    CPP = "cpp"


class TestRunner(StrEnum):
    """Supported deterministic test runners."""

    __test__ = False

    PYTEST = "pytest"
    VITEST = "vitest"
    CTEST = "cmake_ctest"


class VariationDimension(StrEnum):
    """Orthogonal architectural dimensions enforcing substantive task diversity."""

    ROUTING_DISPATCH = "command_routing_and_dispatch"
    CONSTRAINT_VALIDATION = "parameter_constraints_and_validation"
    TYPE_COERCION = "type_system_and_coercion"
    FORMATTING_INTROSPECTION = "formatting_and_structured_introspection"
    CONTEXT_LIFECYCLE = "runtime_context_and_lifecycle_hooks"
    ASYNC_STREAMING = "streaming_and_serialization"
    SCHEMA_TRANSFORMATION = "schema_composition_and_transformation"
    ERROR_DIAGNOSTICS = "structured_error_diagnostics"


class SymbolSummary(BaseModel):
    """Lightweight summary of a public class or function in a module."""

    name: str
    kind: str  # "class" | "function" | "method"
    signature: str = ""
    docstring: str = ""
    line: int = 0


class ModuleInfo(BaseModel):
    """Indexed source module inside a target repository."""

    rel_path: str
    lines: int
    imports: list[str] = Field(default_factory=list)
    symbols: list[SymbolSummary] = Field(default_factory=list)


class RepoCartography(BaseModel):
    """Complete architectural map of a pinned repository commit."""

    repo_url: str
    repo_slug: str
    base_commit: str = Field(min_length=40, max_length=40)
    tag_or_ref: str = ""
    language: Language
    test_runner: TestRunner
    license_id: str = "UNKNOWN"
    build_commands: list[str] = Field(default_factory=list)
    test_command: str = ""
    modules: list[ModuleInfo] = Field(default_factory=list)
    existing_public_symbols: list[str] = Field(default_factory=list)
    baseline_test_files: list[str] = Field(default_factory=list)
    baseline_test_node_ids: list[str] = Field(default_factory=list)
    baseline_passed: bool = False
    analyzed_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class FeatureBlueprint(BaseModel):
    """Structured plan for one novel, orthogonal feature-development task."""

    task_id: str = Field(description="URL/filesystem-safe slug, e.g. click-option-mutex-groups")
    title: str
    dimension: VariationDimension
    difficulty: str = "medium"  # easy | medium | hard
    target_modules: list[str] = Field(min_length=1)
    summary: str
    public_api_additions: list[str] = Field(min_length=1)
    behavioral_rules: list[str] = Field(min_length=2)
    edge_cases: list[str] = Field(min_length=2)
    backwards_compatibility: list[str] = Field(default_factory=list)
    rationale: str = ""


class SynthesizedTask(BaseModel):
    """Complete synthesized content before packaging into Harbor directory layout."""

    blueprint: FeatureBlueprint
    instruction_md: str
    patch_diff: str
    feature_test_filename: str
    feature_test_code: str
    fail_to_pass_ids: list[str] = Field(min_length=1)
    pass_to_pass_ids: list[str] = Field(min_length=1)
    repair_attempts: int = 0
    preflight_passed: bool = True
    model_used: str = ""


class StaticAuditResult(BaseModel):
    """Static Harbor v0.25.x compliance & anti-contamination checks."""

    harbor_lint_passed: bool
    harbor_lint_findings: list[dict[str, Any]] = Field(default_factory=list)
    canary_present: bool
    base_commit_valid: bool
    instruction_leak_free: bool
    leak_findings: list[str] = Field(default_factory=list)
    patch_touches_only_src: bool
    is_feature_not_bugfix: bool
    passed: bool


class HarborRunOutcome(BaseModel):
    """Result of executing `harbor run` inside Docker."""

    agent: str  # "nop" | "oracle" | custom agent
    reward: float | None = None
    trial_dir: str = ""
    stdout_tail: str = ""
    error: str | None = None
    duration_sec: float = 0.0
    details: dict[str, Any] = Field(default_factory=dict)


class MutantOutcome(BaseModel):
    """Outcome of running a single deliberately broken mutant against tests/."""

    mutant_id: str
    strategy: str
    description: str
    reward: float | None = None
    killed: bool = False
    error: str | None = None


class MutationReport(BaseModel):
    """Aggregated mutation-testing evidence proving suite sensitivity."""

    task_id: str
    total_mutants: int = 0
    killed_mutants: int = 0
    kill_rate: float = 0.0
    mutants: list[MutantOutcome] = Field(default_factory=list)


class SpecAuditReport(BaseModel):
    """Blind agent specification completeness & ambiguity assessment."""

    task_id: str
    reward_hacking_check: str = "PASS"
    task_specification_check: str = "PASS"
    ambiguity_notes: list[str] = Field(default_factory=list)
    blind_solver_attempted: bool = False
    blind_solver_reward: float | None = None


class TaskValidationReport(BaseModel):
    """Complete evidence dossier for a single Harbor task package."""

    task_id: str
    task_dir: str
    dimension: str
    base_commit: str
    static_audit: StaticAuditResult
    nop_run: HarborRunOutcome
    oracle_run: HarborRunOutcome
    mutation_report: MutationReport | None = None
    spec_audit: SpecAuditReport | None = None
    valid_matrix: bool = False
    validated_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class FactoryRunReport(BaseModel):
    """Top-level report emitted by a full Task Factory run."""

    run_id: str
    repo_url: str
    base_commit: str
    language: Language
    tasks_requested: int
    tasks_generated: int
    tasks_validated: int
    pairwise_diversity_score: float = 0.0
    task_reports: list[TaskValidationReport] = Field(default_factory=list)
    output_dir: str = ""
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class BlindSolverOutcome(BaseModel):
    """Outcome of asking a blind LLM solver to implement instruction.md with zero test/solution visibility."""

    task_id: str
    model_id: str
    patch_applied: bool = False
    reward: float | None = None
    fail_to_pass_passed: int = 0
    fail_to_pass_total: int = 0
    pass_to_pass_passed: int = 0
    pass_to_pass_total: int = 0
    duration_sec: float = 0.0
    error: str | None = None


class BenchmarkReport(BaseModel):
    """Aggregated blind multi-model benchmark results across task packages."""

    models_evaluated: list[str] = Field(default_factory=list)
    outcomes: list[BlindSolverOutcome] = Field(default_factory=list)
    mean_reward_by_model: dict[str, float] = Field(default_factory=dict)
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


def ensure_dir(path: Path) -> Path:
    """Create directory if missing and return it."""
    path.mkdir(parents=True, exist_ok=True)
    return path
