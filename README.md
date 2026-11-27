# HarborForge — Automated Coding Task Factory for Harbor v0.25.x

> **Team TwinTech** (Jeffrey Ryan & Imaya Thillai S) | **Innodata AI Hackathon — Track 1: Coding Task Factory**

HarborForge is a reusable, multi-language automated coding benchmark factory built on **Harbor v0.25.x** (`harbor==0.25.*`). Given any verified baseline commit of the designated repositories (`pallets/click`, `colinhacks/zod`, `open-source-parsers/jsoncpp`), HarborForge maps repository architecture, plans orthogonal feature-development blueprints, synthesizes leak-free `instruction.md` + surgical `patch.diff` + verification tests inside isolated git worktrees, and validates every package in Harbor Docker containers with AST mutation testing and blind multi-model benchmarking.

---

## Verified Validation Results (`pallets/click @ 8.5.1`)

- **Pinned Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Pairwise Diversity Index**: **`0.9968`** across 5 distinct `VariationDimension` axes & 5 disjoint Click modules
- **Harbor Matrix**: **5/5 VALID** (`harbor lint` PASS, `nop = 0.0` with `0/6 F2P` & `562/562 P2P`, `oracle = 1.0` with `6/6 F2P` & `562/562 P2P`)
- **Docker AST & Patch Mutation Gate**: **15 / 15 mutants killed (`100%`)**
- **Impartial LLM Spec Audit**: **5 / 5 PASS** (0 ambiguity notes)
- **Blind Multi-Model Benchmark (`instruction.md` only)**: `gemini-3.5-flash-lite` (**93.33%**), `gemini-3.1-flash-lite` (**93.33%**), `gemini-flash-lite-latest` (**36.67%**) — 0 regressions across all trials

| Task ID | Dimension | Module(s) | `nop` | `oracle` | Mutants | Spec |
|---|---|---|---|---|---|---|
| [`custom-numeric-unit-type-coercion`](generated_tasks/custom-numeric-unit-type-coercion) | `type_system_and_coercion` | `types.py`, `__init__.py` | `0.0` (`0/6`, `562/562`) | `1.0` (`6/6`, `562/562`) | `3/3 (100%)` | PASS |
| [`command-execution-timing-lifecycle-hooks`](generated_tasks/command-execution-timing-lifecycle-hooks) | `runtime_context_and_lifecycle_hooks` | `core.py` | `0.0` (`0/6`, `562/562`) | `1.0` (`6/6`, `562/562`) | `3/3 (100%)` | PASS |
| [`json-schema-help-formatter`](generated_tasks/json-schema-help-formatter) | `formatting_and_structured_introspection` | `formatting.py` | `0.0` (`0/6`, `562/562`) | `1.0` (`6/6`, `562/562`) | `3/3 (100%)` | PASS |
| [`structured-exception-diagnostics`](generated_tasks/structured-exception-diagnostics) | `structured_error_diagnostics` | `exceptions.py` | `0.0` (`0/6`, `562/562`) | `1.0` (`6/6`, `562/562`) | `3/3 (100%)` | PASS |
| [`option-alias-prefix-normalizer`](generated_tasks/option-alias-prefix-normalizer) | `parameter_constraints_and_validation` | `parser.py` | `0.0` (`0/6`, `562/562`) | `1.0` (`6/6`, `562/562`) | `3/3 (100%)` | PASS |

---

## Architecture & Key Artifacts

![HarborForge Architecture](docs/assets/architecture_diagram.png)

- **Technical Report**: [docs/TECHNICAL_REPORT.md](docs/TECHNICAL_REPORT.md)
- **Solution Presentation Deck**: [docs/HarborForge_Solution_Deck.pptx](docs/HarborForge_Solution_Deck.pptx)
- **Walkthrough & Demo Script**: [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md)
- **Submission Form Copy**: [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md)
- **Interactive & Static Evidence**: [reports/final_matrix.html](reports/final_matrix.html), [reports/validation_matrix.json](reports/validation_matrix.json), [reports/benchmark_results.json](reports/benchmark_results.json)

---

## Quickstart & Commands

```bash
# 1. Install dependencies & configure API keys (keep .env private)
uv sync
cp .env.example .env

# 2. Verify test suite & linter
uv run pytest -v
uv run ruff check src tests

# 3. Analyze any supported repository (Python, TypeScript, C++)
uv run taskforge analyze https://github.com/pallets/click --ref 8.5.1
uv run taskforge analyze https://github.com/colinhacks/zod --no-verify-baseline
uv run taskforge analyze https://github.com/open-source-parsers/jsoncpp --no-verify-baseline

# 4. Run full automated factory or validate existing Harbor packages in Docker
uv run taskforge generate https://github.com/pallets/click --ref 8.5.1 --count 5 --out generated_tasks
uv run taskforge validate generated_tasks
uv run taskforge mutate generated_tasks/custom-numeric-unit-type-coercion
uv run taskforge benchmark generated_tasks -m gemini:gemini-3.5-flash-lite -m gemini:gemini-3.1-flash-lite

# 5. Launch interactive web inspector dashboard
uv run taskforge serve --port 8088
```

### Direct Harbor v0.25.x CLI Commands

```bash
uv run harbor lint generated_tasks/custom-numeric-unit-type-coercion
uv run harbor run -p generated_tasks/custom-numeric-unit-type-coercion -a nop -k 1 -o jobs/demo_nop --no-delete -y
uv run harbor run -p generated_tasks/custom-numeric-unit-type-coercion -a oracle -k 1 -o jobs/demo_oracle --no-delete -y
```
