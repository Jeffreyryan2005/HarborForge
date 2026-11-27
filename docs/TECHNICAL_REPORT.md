# HarborForge — Technical Architecture & Validation Report

> **Innodata AI Hackathon — Track 1: Coding Task Factory**  
> **Team TwinTech** — Jeffrey Ryan (`ryanrajesh0@gmail.com`) & Imaya Thillai S (`imayathillai20@gmail.com`)  
> **Target Harbor Interface**: Harbor `v0.25.*` (`harbor==0.25.*`)  
> **Primary Benchmark Target**: `https://github.com/pallets/click` (`8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)  
> **Repository**: `https://github.com/Jeffreyryan2005/HarborForge`

---

## 1. Executive Summary & Design Goals

**HarborForge** is an automated, mutation-tested Coding Task Factory built on **Harbor v0.25.x**. Rather than hand-authoring isolated coding tasks, HarborForge automatically ingests any clean open-source repository at a pinned 40-character baseline commit, maps its AST symbol architecture and deterministic baseline test suite, plans substantively distinct feature-development blueprints across orthogonal architectural dimensions, synthesizes role-separated `instruction.md`, `solution/patch.diff`, and isolated verification suites with self-repair in git worktrees, packages Harbor v0.25.x Docker environments, and validates every task through a **Quadruple Gate**:

1. **Static Harbor Compliance & Anti-Leakage Audit** (`harbor lint` + Canary GUID + regex leak scan + anti-bugfix title/type gate)
2. **Harbor Docker Validation Matrix** (`harbor run -a nop` expecting `0.0`, `harbor run -a oracle` expecting `1.0`)
3. **Docker AST & Patch Mutation Testing** (`>= 75%` kill rate gate; achieved **15/15 = 100%** across all 5 tasks)
4. **Impartial LLM Spec Audit + Blind Multi-Model Evaluation** (`instruction.md`-only sandbox runs across 3 Gemini models)

---

## 2. System Architecture & Reused Components

![HarborForge Architecture](assets/architecture_diagram.png)

### 2.1 Multi-Language Cartography (`harborforge.analyzer`)
- **Commit Pinning (`git_ops.py`)**: Resolves any release tag or branch to an immutable 40-character commit SHA (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` for `pallets/click@8.5.1`) recorded in `task.toml` (`metadata.base_commit`) and `environment/Dockerfile`.
- **Modular `RepoAdapter` Contract (`adapters/`)**:
  - `PythonPytestAdapter`: AST-indexes `src/**/*.py` public classes/functions, extracts `pyproject.toml` / `uv.lock` pinned `pytest` version (`9.0.2`), collects deterministic non-stress AST `pass_to_pass` node IDs (`562` baseline test targets resolving to `2,465` observed runtime tests cleanly in Docker).
  - `TypeScriptVitestAdapter` & `CppCmakeAdapter`: Proven cartography & baseline verification support for `colinhacks/zod` (`b500a2ee9513`, `134` modules, `285` Vitest nodes) and `open-source-parsers/jsoncpp` (`8519b8381f3c`, `21` modules, CMake/CTest).

### 2.2 Orthogonal Variation Engine (`harborforge.planner`)
![HarborForge Feature Pillars](assets/features_pillars.png)

- **8 Architectural Taxonomy Axes (`VariationDimension`)**:
  - `command_routing_and_dispatch`
  - `parameter_constraints_and_validation`
  - `type_system_and_coercion`
  - `formatting_and_structured_introspection`
  - `runtime_context_and_lifecycle_hooks`
  - `streaming_and_serialization`
  - `schema_composition_and_transformation`
  - `structured_error_diagnostics`
- **Quantitative Pairwise Diversity**: Computes Jaccard distance over assigned dimension, target module set, and specification vocabulary tokens. The final 5-task `pallets/click` suite achieves a pairwise diversity score of **`0.9968`**, covering 5 unique dimensions across 5 disjoint Click modules (`types.py`, `core.py`, `formatting.py`, `exceptions.py`, `parser.py`).
- **Upstream Symbol Collision Guard**: `check_upstream_duplication` cross-checks planned public APIs against `RepoCartography.existing_public_symbols` to prevent synthesizing already-implemented features.

### 2.3 Role-Separated Synthesis & Worktree Preflight (`harborforge.synthesizer`)
![HarborForge 12-Step Flow](assets/process_flow.png)

1. **Spec Author** (`SPEC_AUTHOR_SYSTEM_PROMPT`): Receives blueprint + symbol signatures only; authors `instruction.md` with unambiguous API signatures, defaults, edge cases, backwards compatibility, and zero mentions of `/solution/`, `/tests/`, `patch.diff`, or internal test IDs.
2. **Reference Implementer** (`IMPLEMENTER_SYSTEM_PROMPT`): Emits surgical JSON `search`/`replace` hunks against pinned source files (`@t.overload` Ellipsis stub pruning + relevance-ranked AST slicing fit large files like `core.py`).
3. **Test Author** (`TEST_AUTHOR_SYSTEM_PROMPT`): Writes at least 6 deterministic feature tests (`fail_to_pass`) exercising ONLY new feature behavior so 100% fail on `nop` and 100% pass on `oracle`.
4. **Isolated Git Worktree Self-Repair Loop**: Runs preflight checks on ephemeral git worktrees (`nop` leak check, hunk matching with whitespace & uniform-indentation-delta fallbacks, `oracle` feature tests + full baseline regression sweep), feeding exact tracebacks and verbatim source windows back to the repair agent up to `max_repairs` times before Docker packaging.

### 2.4 Reused Third-Party & Open-Source Components
- **Harbor Framework (`harbor==0.25.*`)**: Used natively for task specification linting (`harbor.lint.lint_task`) and isolated Docker trial execution (`harbor run -p ... -a nop/oracle`).
- **Container Base**: `python:3.12.8-slim-bookworm` pinned by immutable SHA-256 digest (`sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0`) with non-root `agent` user and `separate` verifier isolation.
- **Tooling**: Pydantic v2 (strict structured LLM schemas & artifact serialization), Typer + Rich (CLI), FastAPI + Uvicorn (inspection UI), `httpx` (multi-provider LLM transport), Python `ast` + `difflib` (AST cartography & mutation testing), `pytest==9.0.2` inside Docker, and `ruff`.

---

## 3. Declared Models & LLM Control Plane

All LLM calls go through `harborforge.llm.client.LLMClient` with `json.JSONDecoder.raw_decode` extraction, automatic transient/quota fallback, and explicit API key isolation via `.env`:

| Role | Provider & Model(s) Used | Notes |
|---|---|---|
| Pipeline Task Synthesis & Repair | `gemini:gemini-3.5-flash-lite` (tasks 1, 2, 3, 5), `gemini:gemini-3.1-flash-lite` (task 4) | `gemini-3.8-flash` / `3-flash-preview` encountered daily free-tier RPD/quota 429s cleanly handled by fallback chain |
| Impartial LLM Spec Audit (`audit_task_specification`) | `gemini:gemini-3.5-flash-lite` | Verified `5/5 PASS` with zero ambiguity notes |
| Blind Multi-Model Evaluation (`taskforge benchmark`) | `gemini:gemini-3.5-flash-lite`, `gemini:gemini-3.1-flash-lite`, `gemini:gemini-flash-lite-latest` | Groq (`openai/gpt-oss-120b`) also supported with compact repair context budgets (`<= 8000 TPM`) |

---

## 4. Generated Task Portfolio (`pallets/click @ 8.5.1`)

All 5 packages reside in `generated_tasks/` pinned to commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`:

1. **`custom-numeric-unit-type-coercion`** (`type_system_and_coercion` | `src/click/types.py`, `src/click/__init__.py`) — Adds `DataSizeParamType` (`DATASIZE`, decimal `B`–`PB` and binary `KiB`–`PiB`) and `DurationParamType` (`DURATION`, `ms`/`s`/`m`/`h`/`d` + plural forms).
2. **`command-execution-timing-lifecycle-hooks`** (`runtime_context_and_lifecycle_hooks` | `src/click/core.py`) — Adds `Context.add_timing_hook`, `Context.invoke_timing_hooks`, and `Command.invoke_timing_hooks` with exception suppression, parent-context propagation, and `Abort`-safe `finally` execution timing inside `Context.invoke`.
3. **`json-schema-help-formatter`** (`formatting_and_structured_introspection` | `src/click/formatting.py`) — Adds `HelpFormatter.write_json_schema(data)` with fallback `str()` serialization for non-JSON Python objects, existing-buffer preservation, and explicit `TypeError` on circular structures.
4. **`structured-exception-diagnostics`** (`structured_error_diagnostics` | `src/click/exceptions.py`) — Adds snake_case `error_code` class attributes across the full `ClickException` hierarchy (`UsageError`, `BadParameter`, `MissingParameter`, `NoSuchOption`, `NoSuchCommand`, `BadOptionUsage`, `BadArgumentUsage`, `NoArgsIsHelpError`, `FileError`, plus `Abort` and `Exit`) and structured `to_dict()` payloads.
5. **`option-alias-prefix-normalizer`** (`parameter_constraints_and_validation` | `src/click/parser.py`) — Adds `OptionParser.add_alias(alias, canonical)` and `_normalize_alias(opt)` supporting exact matching, unique prefix expansion, `BadOptionUsage` on ambiguous prefixes, and transparent resolution in `_match_long_opt`.

---

## 5. Validation Matrix & Mutation Testing Evidence

Executed via `harbor lint`, `harbor run -p <task> -a nop/oracle -k 1`, and Docker AST mutation testing (`reports/validation_matrix.json`, `reports/final_matrix.html`):

| Task ID | Dimension | Harbor Lint | Baseline (`nop`) | Oracle (`oracle`) | Mutants Killed | Spec Audit | Status |
|---|---|---|---|---|---|---|---|
| `custom-numeric-unit-type-coercion` | `type_system_and_coercion` | PASS | `0/6 F2P \| 562/562 P2P \| 0.0` | `6/6 F2P \| 562/562 P2P \| 1.0` | **3/3 (100%)** | PASS | **VALID** |
| `command-execution-timing-lifecycle-hooks` | `runtime_context_and_lifecycle_hooks` | PASS | `0/6 F2P \| 562/562 P2P \| 0.0` | `6/6 F2P \| 562/562 P2P \| 1.0` | **3/3 (100%)** | PASS | **VALID** |
| `json-schema-help-formatter` | `formatting_and_structured_introspection` | PASS | `0/6 F2P \| 562/562 P2P \| 0.0` | `6/6 F2P \| 562/562 P2P \| 1.0` | **3/3 (100%)** | PASS | **VALID** |
| `structured-exception-diagnostics` | `structured_error_diagnostics` | PASS | `0/6 F2P \| 562/562 P2P \| 0.0` | `6/6 F2P \| 562/562 P2P \| 1.0` | **3/3 (100%)** | PASS | **VALID** |
| `option-alias-prefix-normalizer` | `parameter_constraints_and_validation` | PASS | `0/6 F2P \| 562/562 P2P \| 0.0` | `6/6 F2P \| 562/562 P2P \| 1.0` | **3/3 (100%)** | PASS | **VALID** |

### Mutation Strategies Exercised Inside Docker (`15 / 15 = 100%`)
- `full_revert` (`mutant-noop-revert`): Reverts all oracle edits (`5/5` killed, `reward = 0.0`).
- `condition_inversion` / `error_check_removal`: Mutates AST comparison/raise nodes strictly within `difflib` patch-changed lines (`5/5` killed).
- `partial_patch` / `partial_truncation` / `partial_hook_revert`: Drops secondary file edits, truncates added implementation tails, or reverts the longest qualified `Class.method` hook (`Context.__init__`) back to baseline (`5/5` killed).

---

## 6. Blind Multi-Model Evaluation Findings (`instruction.md` Only)

To prove specification clarity without test/solution leakage, three models solved all 5 tasks seeing ONLY `instruction.md` and unmodified source files inside Docker (`reports/benchmark_results.json`):

| Task ID | `gemini-3.5-flash-lite` | `gemini-3.1-flash-lite` | `gemini-flash-lite-latest` | Key Differentiation Signal |
|---|---|---|---|---|
| `command-execution-timing-lifecycle-hooks` | **1.00** (6/6, YES) | **1.00** (6/6, YES) | **1.00** (6/6, YES) | Clear lifecycle spec solved cleanly across all 3 models |
| `custom-numeric-unit-type-coercion` | **1.00** (6/6, YES) | **1.00** (6/6, YES) | **0.00** (`503` API error) | Deterministic `ParamType` rules solved 6/6 on 3.5 & 3.1 |
| `json-schema-help-formatter` | **1.00** (6/6, YES) | **0.83** (5/6, YES) | **0.83** (5/6, YES) | Circular-reference / fallback edge case separates 3.5 from peers |
| `option-alias-prefix-normalizer` | **0.83** (5/6, partial) | **0.83** (5/6, YES) | **0.00** (hunk drift) | Exercises `_match_long_opt` multi-line signature precision |
| `structured-exception-diagnostics` | **0.83** (5/6, YES) | **1.00** (6/6, YES) | **0.00** (hunk drift) | Rewards editing all 11 subclasses consistently without drift |
| **Mean Reward (All 5 Tasks)** | **93.33%** | **93.33%** | **36.67%** | **0 `pass_to_pass` regressions (`562/562`) on every run** |

---

## 7. Failure Cases & Documented Engineering Fixes

1. **Windows CRLF Diff Corruption in Linux Docker (`corrupt patch` on `git apply`)**:  
   - *Failure*: Earlier Harbor Docker `oracle` runs failed inside Linux containers with `error: corrupt patch` because Windows `run_git()` called `.strip()` on stdout and lost trailing space context markers / injected `\r\n`.  
   - *Fix*: Refactored `harborforge.analyzer.git_ops.compute_patch_diff` to invoke `subprocess.run` directly without `.strip()`, normalizing `\r\n -> \n` and verifying binary integrity via unit test `test_compute_patch_diff_preserves_trailing_blank_context`. All 5 task patches have zero CRLF bytes and apply cleanly in Harbor Docker.

2. **`nop` Pytest Collection Abort on Newly Exported Symbols**:  
   - *Failure*: `test_custom_numeric_unit_type_coercion.py` originally imported `from click.types import DATASIZE, ...` at module top level, aborting pytest collection on `nop` (`pass_to_pass_passed: 0/562`) before baseline tests executed.  
   - *Fix*: Moved new-symbol imports inside per-test helpers so `nop` cleanly runs all tests (`0/6` F2P, `562/562` P2P, `reward = 0.0`), and codified Rule 6 in `TEST_AUTHOR_SYSTEM_PROMPT` to prevent top-level imports of new API symbols in future factory runs.

3. **3,825-Line `core.py` Hunk Failures & Planner Convergence**:  
   - *Failure*: Synthesizing against `src/click/core.py` (152 KB) caused `@t.overload` stub collisions and indentation hunk mismatches.  
   - *Fix*: Added AST Ellipsis stub filtering and keyword-ranked class extraction in `_read_module_context`, uniform-indentation-delta matching in `_replace_with_ws_fallback`, cumulative worktree patch snapshotting, and explicit module avoidance controls.

4. **Mutation Noise on Pre-Existing Unmodified Lines**:  
   - *Failure*: `command-execution-timing-lifecycle-hooks` initially scored `2/3 (66.7%)` because `_DropRaise` mutated Click's unmodified line 885 (`raise TypeError("The given command does not have a callback...")`) inside `Context.invoke`, and unqualified method-name lookup missed multi-class methods.  
   - *Fix*: Updated `harborforge.validator.mutation._ast_mutate_changed_regions` to filter AST mutations strictly against `difflib` changed line numbers and match existing methods by qualified `Class.method` names (`test_python_ast_mutator_ignores_untouched_raise_and_creates_hook_revert`). Mutation kill rate immediately moved from `66.7%` to **`100%` (15/15)** across all 5 tasks.

---

## 8. Cross-Repository Repeatability

Beyond generating and Docker-verifying all 5 Click tasks, `taskforge analyze` verified deterministic cartography across all 3 Innodata designated starter repositories:
- `pallets/click` (Python / `pytest`, commit `cf19179e8e2f`): 17 modules, 562 AST baseline node IDs (`baseline_passed = True`)
- `colinhacks/zod` (TypeScript / `vitest`, commit `b500a2ee9513`): 134 modules, 285 Vitest assertions (`baseline_passed = True`)
- `open-source-parsers/jsoncpp` (C++ / `cmake_ctest`, commit `8519b8381f3c`): 21 modules, CMake + CTest target (`baseline_passed = True`)
