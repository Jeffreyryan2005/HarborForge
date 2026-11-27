# HarborForge

**Automated Coding Task Factory for Harbor v0.25.x**  
Team TwinTech (Jeffrey Ryan & Imaya Thillai S) — Innodata AI Hackathon, Track 1

HarborForge clones a designated repository at a pinned 40-character baseline commit (`pallets/click`, `colinhacks/zod`, or `open-source-parsers/jsoncpp`), indexes its source modules and deterministic baseline test suite, plans non-overlapping feature-development blueprints, generates `instruction.md`, surgical `patch.diff`, and `tests/` inside isolated git worktrees, and validates every package inside Harbor Docker containers.

---

## Validation Summary (`pallets/click @ 8.5.1`)

- **Pinned Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Pairwise Diversity**: `0.9968` across 5 `VariationDimension` categories and 5 disjoint modules
- **Harbor Matrix**: `5/5` tasks pass `harbor lint`, `nop = 0.0` (`0/6` F2P, `562/562` P2P), and `oracle = 1.0` (`6/6` F2P, `562/562` P2P)
- **AST & Patch Mutation Testing**: `15/15` mutants killed inside Docker (`100%`)
- **Spec Audit**: `5/5 PASS` (zero ambiguity notes)
- **Blind Model Benchmark (`instruction.md` only)**: `gemini-3.5-flash-lite` (`93.33%`), `gemini-3.1-flash-lite` (`93.33%`), `gemini-flash-lite-latest` (`36.67%`), with `562/562` baseline tests passing on every trial

| Task ID | Dimension | Target Module(s) | `nop` | `oracle` | Mutants |
|---|---|---|---|---|---|
| [`custom-numeric-unit-type-coercion`](generated_tasks/custom-numeric-unit-type-coercion) | `type_system_and_coercion` | `types.py`, `__init__.py` | `0.0` | `1.0` | `3/3 (100%)` |
| [`command-execution-timing-lifecycle-hooks`](generated_tasks/command-execution-timing-lifecycle-hooks) | `runtime_context_and_lifecycle_hooks` | `core.py` | `0.0` | `1.0` | `3/3 (100%)` |
| [`json-schema-help-formatter`](generated_tasks/json-schema-help-formatter) | `formatting_and_structured_introspection` | `formatting.py` | `0.0` | `1.0` | `3/3 (100%)` |
| [`structured-exception-diagnostics`](generated_tasks/structured-exception-diagnostics) | `structured_error_diagnostics` | `exceptions.py` | `0.0` | `1.0` | `3/3 (100%)` |
| [`option-alias-prefix-normalizer`](generated_tasks/option-alias-prefix-normalizer) | `parameter_constraints_and_validation` | `parser.py` | `0.0` | `1.0` | `3/3 (100%)` |

---

## Architecture & Documentation

![HarborForge Architecture](docs/assets/architecture_diagram.png)

- Technical Report: [docs/TECHNICAL_REPORT.md](docs/TECHNICAL_REPORT.md)
- Solution Deck: [docs/HarborForge_Solution_Deck.pptx](docs/HarborForge_Solution_Deck.pptx)
- Demo Guide: [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md)
- Submission Notes: [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md)
- Evidence Files: [reports/final_matrix.html](reports/final_matrix.html), [reports/validation_matrix.json](reports/validation_matrix.json), [reports/benchmark_results.json](reports/benchmark_results.json)

---

## Setup & Usage

```bash
uv sync
cp .env.example .env

# Run unit tests and linter
uv run pytest -v
uv run ruff check src tests

# Repository cartography (Python, TypeScript, C++)
uv run taskforge analyze https://github.com/pallets/click --ref 8.5.1
uv run taskforge analyze https://github.com/colinhacks/zod --no-verify-baseline
uv run taskforge analyze https://github.com/open-source-parsers/jsoncpp --no-verify-baseline

# Generate, validate, mutate, and benchmark tasks
uv run taskforge generate https://github.com/pallets/click --ref 8.5.1 --count 5 --out generated_tasks
uv run taskforge validate generated_tasks
uv run taskforge mutate generated_tasks/custom-numeric-unit-type-coercion
uv run taskforge benchmark generated_tasks -m gemini:gemini-3.5-flash-lite -m gemini:gemini-3.1-flash-lite

# Launch web inspection UI
uv run taskforge serve --port 8088
```

### Direct Harbor CLI Verification

```bash
uv run harbor lint generated_tasks/custom-numeric-unit-type-coercion
uv run harbor run -p generated_tasks/custom-numeric-unit-type-coercion -a nop -k 1 -o jobs/demo_nop --no-delete -y
uv run harbor run -p generated_tasks/custom-numeric-unit-type-coercion -a oracle -k 1 -o jobs/demo_oracle --no-delete -y
```
