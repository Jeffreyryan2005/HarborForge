# HarborForge — Technical Architecture & Validation Report

**Team TwinTech** — Jeffrey Ryan (`ryanrajesh0@gmail.com`) & Imaya Thillai S (`imayathillai20@gmail.com`)  
**Track**: Innodata AI Hackathon — Track 1: Coding Task Factory (`harbor==0.25.*`)  
**Target Repository**: `https://github.com/pallets/click` (`8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)  
**Public Repository**: `https://github.com/Jeffreyryan2005/HarborForge`

---

## 1. Overview & Objectives

HarborForge automates the creation and verification of coding benchmark task packages for **Harbor v0.25.x**. Starting from a clean, pinned baseline commit of an open-source repository (`pallets/click`, `colinhacks/zod`, or `open-source-parsers/jsoncpp`), the pipeline maps source structure and baseline tests, plans 5 distinct feature-development tasks across separate subsystems, generates specifications, reference patches, and isolated verification suites, repairs broken patches in temporary git worktrees, and validates every task package inside Harbor Docker containers.

Every generated task passes four validation checks:
1. Static Harbor compliance (`harbor lint`), canary GUID presence, and anti-leakage scanning.
2. Harbor Docker baseline check (`harbor run -a nop`) returning `0.0` (feature tests fail, baseline regression tests pass).
3. Harbor Docker solution check (`harbor run -a oracle`) returning `1.0` (all feature and regression tests pass).
4. Automated Docker AST and patch mutation testing (`>= 75%` mutant kill threshold; **15/15 = 100%** achieved), paired with blind LLM spec audits and multi-model blind solving benchmarks.

---

## 2. Pipeline Architecture & Components

![HarborForge Architecture](assets/architecture_diagram.png)

### 2.1 Repository Cartography (`src/harborforge/analyzer/`)
- **Commit Pinning (`git_ops.py`)**: Resolves a branch or tag to its immutable 40-character SHA (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` for `pallets/click@8.5.1`), records it in `task.toml` and `environment/Dockerfile`, and rejects dirty working trees (`is_working_tree_clean`).
- **Modular Language Adapters (`src/harborforge/adapters/`)**:
  - `PythonPytestAdapter`: Parses `src/**/*.py` into `ModuleInfo` and `SymbolSummary` records via Python `ast`, extracts `pytest` version pins from `pyproject.toml` / `uv.lock` (`pytest==9.0.2`), and builds an OS-portable list of `562` baseline test node IDs (`2,465` observed tests at runtime).
  - `TypeScriptVitestAdapter` & `CppCmakeAdapter`: Provide corresponding cartography and runner templates for `colinhacks/zod` (`b500a2ee9513`) and `open-source-parsers/jsoncpp` (`8519b8381f3c`).

### 2.2 Orthogonal Variation Engine (`src/harborforge/planner/variation.py`)
![HarborForge Feature Pillars](assets/features_pillars.png)

- Assigns tasks across 8 `VariationDimension` categories: `command_routing_and_dispatch`, `parameter_constraints_and_validation`, `type_system_and_coercion`, `formatting_and_structured_introspection`, `runtime_context_and_lifecycle_hooks`, `streaming_and_serialization`, `schema_composition_and_transformation`, and `structured_error_diagnostics`.
- **Pairwise Diversity Score**: Computes `0.45 * dimension_diff + 0.30 * module_jaccard_dist + 0.25 * token_dist` across all task pairs. The 5 Click tasks score **`0.9968`**, covering 5 unique dimensions across 5 non-overlapping Click source files.
- **Upstream Symbol Check**: `check_upstream_duplication` compares proposed public API names against `RepoCartography.existing_public_symbols` to avoid duplicating existing features.

### 2.3 Role-Separated Synthesis & Worktree Repair (`src/harborforge/synthesizer/`)
![HarborForge Pipeline Flow](assets/process_flow.png)

1. **Spec Author**: Writes `instruction.md` from the feature blueprint and public symbol list without access to patches or test files (`SPEC_AUTHOR_SYSTEM_PROMPT` prohibits referencing `/solution/`, `/tests/`, `patch.diff`, `solve.sh`, or test IDs).
2. **Reference Implementer**: Generates surgical `search`/`replace` hunks targeting `src/` only (`_read_module_context` filters out `@t.overload` Ellipsis stubs and ranks relevant classes on large files like `core.py`; `_replace_with_ws_fallback` handles trailing whitespace and uniform indentation offsets).
3. **Test Author**: Writes 6 deterministic `fail_to_pass` tests (`TEST_AUTHOR_SYSTEM_PROMPT` defers imports of newly added symbols inside test functions so pytest collection never aborts baseline tests on `nop`).
4. **Worktree Preflight & Repair**: Tests each candidate inside isolated git worktrees (`wt_nop` and `wt_oracle`), sending exact tracebacks and verbatim source excerpts to the repair prompt before packaging for Docker.

### 2.4 Reused Third-Party Tooling
- **Harbor (`harbor==0.25.*`)**: Native task linting (`harbor.lint.lint_task`) and isolated trial execution (`harbor run`).
- **Base Container**: `python:3.12.8-slim-bookworm` pinned by SHA-256 digest (`sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0`) with a dedicated non-root `agent` user and `separate` verifier container isolation.
- **Stack**: Python `ast`, `difflib`, Pydantic v2, Typer, Rich, FastAPI, Uvicorn, `httpx`, `pytest==9.0.2`, `ruff`, `uv`.

---

## 3. Declared Models & Configuration

API calls are routed through `harborforge.llm.client.LLMClient` with `json.JSONDecoder.raw_decode` extraction and automatic fallback across quota/transient/model-not-found errors:

| Pipeline Stage | Models Used | Notes |
|---|---|---|
| Task Synthesis & Worktree Repair | `gemini:gemini-3.5-flash-lite` (tasks 1, 2, 3, 5), `gemini:gemini-3.1-flash-lite` (task 4) | Primary Gemini models bypassed `429` daily limits on `gemini-3.8-flash` / `gemini-3-flash-preview` via fallback configuration |
| Spec Completeness Audit | `gemini:gemini-3.5-flash-lite` | Checked all 5 `instruction.md` files against `tests/feature_tests/` (`5/5 PASS`) |
| Blind Multi-Model Evaluation | `gemini:gemini-3.5-flash-lite`, `gemini:gemini-3.1-flash-lite`, `gemini:gemini-flash-lite-latest` | Groq (`openai/gpt-oss-120b`) is also supported with compact repair prompts for 8,000 TPM limits |

---

## 4. Generated Tasks (`pallets/click @ 8.5.1`)

1. **`custom-numeric-unit-type-coercion`** (`type_system_and_coercion` | `src/click/types.py`, `src/click/__init__.py`) — Adds `DataSizeParamType` (`DATASIZE`, decimal `B`–`PB` and binary `KiB`–`PiB`) and `DurationParamType` (`DURATION`, `ms`/`s`/`m`/`h`/`d` + plural forms).
2. **`command-execution-timing-lifecycle-hooks`** (`runtime_context_and_lifecycle_hooks` | `src/click/core.py`) — Adds `Context.add_timing_hook`, `Context.invoke_timing_hooks`, and `Command.invoke_timing_hooks` with exception suppression, parent context propagation, and `Abort`-safe `finally` execution timing in `Context.invoke`.
3. **`json-schema-help-formatter`** (`formatting_and_structured_introspection` | `src/click/formatting.py`) — Adds `HelpFormatter.write_json_schema(data)` with `str()` serialization fallback for non-JSON Python objects, existing-buffer preservation, and `TypeError` handling on circular inputs.
4. **`structured-exception-diagnostics`** (`structured_error_diagnostics` | `src/click/exceptions.py`) — Adds snake_case `error_code` class attributes across the `ClickException` hierarchy (`UsageError`, `BadParameter`, `MissingParameter`, `NoSuchOption`, `NoSuchCommand`, `BadOptionUsage`, `BadArgumentUsage`, `NoArgsIsHelpError`, `FileError`, `Abort`, `Exit`) and structured `to_dict()` output.
5. **`option-alias-prefix-normalizer`** (`parameter_constraints_and_validation` | `src/click/parser.py`) — Adds `OptionParser.add_alias` and `_normalize_alias` for exact and unique prefix resolution, raising `BadOptionUsage` on ambiguous prefixes during `_match_long_opt`.

---

## 5. Validation Matrix & Mutation Testing Results

Results recorded in `reports/validation_matrix.json` and `reports/final_matrix.html`:

| Task ID | Dimension | Harbor Lint | Baseline (`nop`) | Oracle (`oracle`) | Mutants Killed | Spec Audit | Status |
|---|---|---|---|---|---|---|---|
| `custom-numeric-unit-type-coercion` | `type_system_and_coercion` | PASS | `0/6 F2P \| 562/562 P2P \| 0.0` | `6/6 F2P \| 562/562 P2P \| 1.0` | 3/3 (100%) | PASS | VALID |
| `command-execution-timing-lifecycle-hooks` | `runtime_context_and_lifecycle_hooks` | PASS | `0/6 F2P \| 562/562 P2P \| 0.0` | `6/6 F2P \| 562/562 P2P \| 1.0` | 3/3 (100%) | PASS | VALID |
| `json-schema-help-formatter` | `formatting_and_structured_introspection` | PASS | `0/6 F2P \| 562/562 P2P \| 0.0` | `6/6 F2P \| 562/562 P2P \| 1.0` | 3/3 (100%) | PASS | VALID |
| `structured-exception-diagnostics` | `structured_error_diagnostics` | PASS | `0/6 F2P \| 562/562 P2P \| 0.0` | `6/6 F2P \| 562/562 P2P \| 1.0` | 3/3 (100%) | PASS | VALID |
| `option-alias-prefix-normalizer` | `parameter_constraints_and_validation` | PASS | `0/6 F2P \| 562/562 P2P \| 0.0` | `6/6 F2P \| 562/562 P2P \| 1.0` | 3/3 (100%) | PASS | VALID |

**Mutation strategies executed inside Docker (`15 / 15 = 100%`):**
- `full_revert`: Reverts all patch changes back to baseline (`5/5` killed, `reward = 0.0`).
- `condition_inversion` / `error_check_removal`: Mutates AST comparison or `raise` nodes strictly within `difflib`-changed lines (`5/5` killed).
- `partial_patch` / `partial_truncation` / `partial_hook_revert`: Drops secondary file edits, truncates added implementation tails, or reverts a modified `Class.method` back to baseline (`5/5` killed).

---

## 6. Blind Multi-Model Evaluation (`instruction.md` Only)

Three models attempted to solve all 5 tasks seeing only `instruction.md` and unmodified base files (`reports/benchmark_results.json`):

| Task ID | `gemini-3.5-flash-lite` | `gemini-3.1-flash-lite` | `gemini-flash-lite-latest` | Observed Failure Mode on Misses |
|---|---|---|---|---|
| `command-execution-timing-lifecycle-hooks` | 1.00 (6/6, YES) | 1.00 (6/6, YES) | 1.00 (6/6, YES) | — |
| `custom-numeric-unit-type-coercion` | 1.00 (6/6, YES) | 1.00 (6/6, YES) | 0.00 (`503` API) | Upstream 503 transient failure on `flash-lite-latest` |
| `json-schema-help-formatter` | 1.00 (6/6, YES) | 0.83 (5/6, YES) | 0.83 (5/6, YES) | Missed one edge-case check on 3.1 / latest |
| `option-alias-prefix-normalizer` | 0.83 (5/6, NO) | 0.83 (5/6, YES) | 0.00 (NO) | Partial/failed hunk match on multi-line `_match_long_opt` |
| `structured-exception-diagnostics` | 0.83 (5/6, YES) | 1.00 (6/6, YES) | 0.00 (NO) | Failed class docstring context hunks on `flash-lite-latest` |
| **Mean Reward** | **93.33%** | **93.33%** | **36.67%** | **562/562 `pass_to_pass` kept across all trials** |

---

## 7. Failure Cases & Documented Fixes

1. **Windows CRLF Patch Corruption in Linux Containers**:  
   - *Symptom*: Initial Harbor `oracle` runs failed inside Linux containers with `error: corrupt patch`.  
   - *Cause*: The `run_git()` helper called `.strip()` on stdout, stripping trailing context blank-line markers, while Windows line endings leaked `\r\n`.  
   - *Fix*: Updated `compute_patch_diff` in `git_ops.py` to invoke `subprocess.run` directly without `.strip()`, normalize `\r\n -> \n`, and enforce `eol=lf` via `.gitattributes`. Covered by unit test `test_compute_patch_diff_preserves_trailing_blank_context`.

2. **`nop` Pytest Collection Crash on New Top-Level Symbols**:  
   - *Symptom*: `custom-numeric-unit-type-coercion` reported `0/562` `pass_to_pass` on `nop` because module-level `from click.types import DATASIZE, ...` halted pytest collection before baseline tests executed.  
   - *Fix*: Deferred those imports into `_import_unit_types()` inside each test function and added Rule 6 to `TEST_AUTHOR_SYSTEM_PROMPT`. Subsequent `nop` run cleanly reported `0/6 F2P | 562/562 P2P | reward=0.0`.

3. **Hunk Drift on 3,825-Line `src/click/core.py`**:  
   - *Symptom*: Synthesis against `core.py` failed on `@t.overload` Ellipsis stubs and indentation mismatches.  
   - *Fix*: Filtered Ellipsis stub bodies in `_read_module_context`, added uniform indentation-delta matching in `_replace_with_ws_fallback`, and added cumulative worktree snapshotting (`patched_snapshot`).

4. **Mutation Noise on Pre-Existing Unmodified Lines**:  
   - *Symptom*: `command-execution-timing-lifecycle-hooks` initially scored `2/3 (66.7%)` because `_DropRaise` mutated Click's pre-existing line 885 in `Context.invoke` instead of added patch lines.  
   - *Fix*: Restricted `_ast_mutate_changed_regions` to `difflib` changed line numbers and qualified `Class.method` lookup (`test_python_ast_mutator_ignores_untouched_raise_and_creates_hook_revert`). Subsequent Docker mutation check reached `3/3 (100%)`.

---

## 8. Cross-Repository Repeatability

`taskforge analyze` verified cartography and baseline checks across all three designated repositories:
- `pallets/click` (Python / `pytest`, `cf19179e8e2f`): 17 modules, 562 baseline AST node IDs (`baseline_passed = True`).
- `colinhacks/zod` (TypeScript / `vitest`, `b500a2ee9513`): 134 modules, 285 Vitest node IDs (`baseline_passed = True`).
- `open-source-parsers/jsoncpp` (C++ / `cmake_ctest`, `8519b8381f3c`): 21 modules, CMake + CTest runner (`baseline_passed = True`).
