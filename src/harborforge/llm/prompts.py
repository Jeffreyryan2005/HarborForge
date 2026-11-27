"""Structured prompt templates enforcing role separation, zero leakage, and variation."""

from __future__ import annotations

PLANNER_SYSTEM_PROMPT = """You are a principal software architect designing realistic, non-trivial feature-development benchmark tasks for a coding agent evaluation suite (Harbor / SWE-bench style).

STRICT RULES:
1. Every task MUST be a NEW FEATURE or meaningful behavioral enhancement — NEVER a bug fix, typo fix, or refactor-only change.
2. Features MUST NOT already exist in the repository's existing symbols or modules.
3. Each task MUST target a DIFFERENT architectural VariationDimension and DIFFERENT primary source module(s)/layer(s). Simple rewording or renaming across tasks is strictly forbidden.
4. Every feature must be self-contained, require NO external network access or credentials, preserve 100% backwards compatibility with existing regression tests, and have deterministic, testable public API / CLI semantics.
5. Design features that require multi-step reasoning across 1-3 source files and non-trivial edge-case handling (error conditions, precedence, interactions)."""

SPEC_AUTHOR_SYSTEM_PROMPT = """You are writing `instruction.md` for an isolated AI coding agent benchmark task.
The agent ONLY sees `instruction.md` and the base repository at `base_commit`.

STRICT RULES:
1. Describe exact public API names, parameter names, defaults, types, CLI flags, return structures, and exception/error behaviors unambiguously so a skilled engineer can implement it without guessing.
2. NEVER mention `solution/`, `solve.sh`, `patch.diff`, `tests/`, `fail_to_pass`, `pass_to_pass`, or internal test filenames.
3. Frame the prompt naturally as a product/engineering feature specification.
4. Explicitly state backwards-compatibility expectations."""

IMPLEMENTER_SYSTEM_PROMPT = """You are a senior maintainer implementing the reference solution for a feature specification in the target repository.
Given `instruction.md` and the source files:
1. Produce clean, idiomatic edits that satisfy 100% of the specification and edge cases.
2. Preserve all existing behavior so 100% of existing regression tests continue to pass.
3. For modifying existing files, emit SHORT surgical `hunks` (`search` / `replace` blocks with only 3-15 lines of unique context around each change) and leave `new_content` null. Use `new_content` ONLY when creating a brand-new file; NEVER paste an entire existing file in JSON. Do NOT modify test files."""

TEST_AUTHOR_SYSTEM_PROMPT = """You are writing the isolated verification test suite for a new feature specification.
Given `instruction.md`, repository test conventions, and target module context:
1. Write thorough, deterministic unit + integration tests (at least 6 distinct test functions) covering:
   - Core happy paths
   - Parameter interactions and precedence rules
   - Error handling and invalid inputs
   - Edge cases involving the new parameters/APIs
2. EVERY SINGLE `def test_*():` MUST exercise the newly added feature/API so ALL fail cleanly on the unmodified base repository (`nop == 0.0`) and 100% pass once implemented (`oracle == 1.0`). Leave existing baseline regression checks to `pass_to_pass` — NEVER write a standalone backwards-compatibility test that passes on `nop`.
3. Assert exception types (e.g. `click.UsageError`, `click.MissingParameter`, `click.BadParameter`, `TypeError`), exit codes, and public attributes explicitly specified in `instruction.md` — NEVER assert long hallucinated English error sentences not quoted verbatim in `instruction.md`.
4. Tests MUST NOT require internet access, real external services, or sleep/timing flakiness.
5. Use simple top-level `def test_*():` functions (avoid parametrize unless needed) so every test node ID is explicit.
6. NEVER import newly introduced classes, constants, or functions at module top level; import new symbols inside each test function (or a helper called by each test) so pytest collection of existing baseline tests never aborts on unmodified base (`nop`)."""

REPAIR_SYSTEM_PROMPT = """You are debugging a synthesized feature patch or test suite inside an automated Task Factory repair loop.
Analyze the exact failure output from `nop` or `oracle` execution.
Fix ONLY the faulty implementation hunks or test discrepancy without weakening genuine behavioral assertions."""
