"""Orthogonal Variation Engine: plans distinct tasks and scores pairwise diversity."""

from __future__ import annotations

import itertools
import json
import re
from pathlib import Path

from pydantic import BaseModel, Field

from harborforge.llm.client import LLMClient
from harborforge.llm.prompts import PLANNER_SYSTEM_PROMPT
from harborforge.models import FeatureBlueprint, RepoCartography, VariationDimension


class BlueprintBatch(BaseModel):
    """Structured batch of planned orthogonal feature tasks."""

    blueprints: list[FeatureBlueprint] = Field(min_length=1)


_ALL_DIMENSIONS = [
    VariationDimension.ROUTING_DISPATCH,
    VariationDimension.CONSTRAINT_VALIDATION,
    VariationDimension.TYPE_COERCION,
    VariationDimension.FORMATTING_INTROSPECTION,
    VariationDimension.CONTEXT_LIFECYCLE,
    VariationDimension.SCHEMA_TRANSFORMATION,
    VariationDimension.ERROR_DIAGNOSTICS,
    VariationDimension.ASYNC_STREAMING,
]


def _tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9_]{3,}", text.lower())
        if tok not in {"the", "and", "for", "with", "that", "this", "from", "when", "into"}
    }


def compute_pairwise_diversity(blueprints: list[FeatureBlueprint]) -> float:
    """Return a [0.0, 1.0] diversity index across dimensions, modules, and spec tokens."""
    if len(blueprints) < 2:
        return 1.0 if blueprints else 0.0

    pairs = list(itertools.combinations(blueprints, 2))
    scores: list[float] = []
    for a, b in pairs:
        dim_diff = 1.0 if a.dimension != b.dimension else 0.0
        mods_a, mods_b = set(a.target_modules), set(b.target_modules)
        mod_union = mods_a | mods_b
        mod_jaccard_dist = 1.0 - (len(mods_a & mods_b) / len(mod_union)) if mod_union else 1.0

        toks_a = _tokenize(a.title + " " + a.summary + " " + " ".join(a.public_api_additions))
        toks_b = _tokenize(b.title + " " + b.summary + " " + " ".join(b.public_api_additions))
        tok_union = toks_a | toks_b
        tok_dist = 1.0 - (len(toks_a & toks_b) / len(tok_union)) if tok_union else 1.0

        scores.append(0.45 * dim_diff + 0.30 * mod_jaccard_dist + 0.25 * tok_dist)

    return round(sum(scores) / len(scores), 4)


def check_upstream_duplication(
    blueprint: FeatureBlueprint,
    cartography: RepoCartography,
) -> list[str]:
    """Check whether proposed public API symbols already exist in the repository."""
    existing_names = {sym.split(":")[-1].lower() for sym in cartography.existing_public_symbols}
    collisions: list[str] = []
    for item in blueprint.public_api_additions:
        # Extract candidate top-level identifier if formatted like `foo(...)` or `class Bar`
        m = re.match(r"^(?:class|def|function|export)?\s*([A-Za-z_][A-Za-z0-9_]*)", item.strip())
        if m and m.group(1).lower() in existing_names:
            collisions.append(m.group(1))
    return collisions


def plan_orthogonal_tasks(
    cartography: RepoCartography,
    repo_dir: Path,
    llm: LLMClient,
    count: int = 5,
    dimensions: list[VariationDimension] | None = None,
    avoid_modules: set[str] | None = None,
) -> list[FeatureBlueprint]:
    """Use LLM + architectural constraints to plan *count* orthogonal feature tasks."""
    target_dims = dimensions if dimensions is not None else _ALL_DIMENSIONS[: max(count, 5)]
    avoid = avoid_modules or set()
    mods_filtered = [m for m in cartography.modules if m.lines > 30]
    mods_filtered.sort(key=lambda m: (1 if m.rel_path in avoid else 0, m.lines))
    module_summary = [
        {
            "path": m.rel_path,
            "lines": m.lines,
            "symbols": [s.signature for s in m.symbols[:15]],
        }
        for m in mods_filtered
    ][:30]
    avoid_note = (
        f"\nPrefer target_modules NOT in already-covered set {sorted(avoid)} "
        "so tasks maximize architectural spread across distinct files.\n"
        if avoid
        else ""
    )

    user_prompt = (
        f"Target repository: {cartography.repo_slug} ({cartography.language.value}, "
        f"test runner: {cartography.test_runner.value}, commit: {cartography.base_commit})\n\n"
        f"Generate EXACTLY {count} distinct, non-trivial feature-development task blueprint(s).\n"
        f"Strictly assign VariationDimension from ONLY: "
        f"{[d.value for d in target_dims]} (one distinct dimension per blueprint).\n"
        f"{avoid_note}\n"
        "Repository Module Cartography:\n"
        f"{json.dumps(module_summary, indent=2)}\n\n"
        "Ensure all `target_modules` paths match real paths from the cartography above, and "
        "`public_api_additions` do NOT collide with existing symbols."
    )

    batch = llm.complete_json(PLANNER_SYSTEM_PROMPT, user_prompt, BlueprintBatch)
    blueprints = batch.blueprints[:count]

    # Enforce uniqueness of task_id and validate target_modules exist
    valid_paths = {m.rel_path for m in cartography.modules}
    seen_ids: set[str] = set()
    for idx, bp in enumerate(blueprints):
        if bp.task_id in seen_ids:
            bp.task_id = f"{bp.task_id}-{idx + 1}"
        seen_ids.add(bp.task_id)
        bp.target_modules = [p for p in bp.target_modules if p in valid_paths] or [
            cartography.modules[min(idx, len(cartography.modules) - 1)].rel_path
        ]

    return blueprints
