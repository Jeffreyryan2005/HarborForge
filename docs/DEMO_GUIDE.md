# HarborForge — Live Walkthrough & Demo Recording Guide

> **Team TwinTech** | **Jeffrey Ryan** & **Imaya Thillai S**  
> **Track**: Innodata AI Hackathon — Coding Task Factory (`harbor==0.25.*`)  
> **Recommended Duration**: 3–5 Minutes (Architecture → Unattended Pipeline → Live Harbor Verification → Blind Model Benchmark → Web Dashboard)

---

## 1. Pre-Flight Checklist (Before Recording / Live Demo)

1. Confirm Docker Desktop (Linux container backend) is running:
   ```bash
   docker info --format "Docker {{.ServerVersion}} ({{.OSType}})"
   ```
2. Confirm environment variables are loaded (`.env` in repository root, excluded by `.gitignore`):
   ```bash
   uv run pytest -v
   uv run ruff check src tests
   ```
3. Ensure `generated_tasks/`, `reports/`, and `jobs/` are populated or run live commands below.

---

## 2. Storyboard & Exact Commands

### Act 1 — Automated Repo Cartography & Pinned Commit Safety (0:00–0:45)
Show how HarborForge eliminates manual repo setup and stale baseline flakiness by pinning a 40-char commit SHA and filtering baseline tests:
```bash
uv run taskforge analyze https://github.com/pallets/click --ref 8.5.1
```
**Key talking points:**
- Inspects AST module tree & public symbols (`existing_public_symbols`), recording build/test runner semantics through `RepoAdapter`.
- Freezes deterministic baseline passing node IDs into `pass_to_pass` without leaking Windows-specific path separators.

### Act 2 — Orthogonal Feature Planning & Diversity Scoring (0:45–1:30)
Demonstrate the **Orthogonal Variation Engine** producing 5 genuinely distinct feature tasks across separate architectural dimensions (rather than reworded variants or bug fixes):
```bash
uv run taskforge plan https://github.com/pallets/click --ref 8.5.1 --count 5 --out reports/blueprints_click.json
```
**Key talking points:**
- Enforces distinct `VariationDimension` assignments (`command_routing_and_dispatch`, `parameter_constraints_and_validation`, `type_system_and_coercion`, `formatting_and_structured_introspection`, `runtime_context_and_lifecycle_hooks`).
- Scores pairwise Jaccard distance across dimensions, modules, and API surface tokens (`pairwise_diversity_score`).
- Blocks collisions against existing upstream Click symbols and rejects bug-fix framing.

### Act 3 — Unattended Factory Pipeline & Harbor CLI Compliance (1:30–2:30)
Show the full `taskforge generate` pipeline and direct native **Harbor CLI (`0.25.x`)** verification against one generated package:
```bash
# Direct native Harbor linter check (separate verifier, SHA-256 base pin, non-root agent, canary GUID)
uv run harbor lint generated_tasks/<task-id>

# Verify unmodified baseline fails the new feature tests (reward == 0.0)
uv run harbor run -p generated_tasks/<task-id> -a nop -k 1 -o jobs/demo_nop --no-delete -y

# Verify reference solution passes 100% of feature & baseline tests (reward == 1.0)
uv run harbor run -p generated_tasks/<task-id> -a oracle -k 1 -o jobs/demo_oracle --no-delete -y
```
**Key talking points:**
- Every task uses role-separated LLM synthesis (`Spec Author` -> `Reference Implementer` -> `Test Author` -> `Worktree Repair Loop`).
- Grading strictly implements weighted `fail_to_pass` scoring with an instant `0.0` gate on any `pass_to_pass` regression.

### Act 4 — AST Mutation Testing, Blind Eval & Cross-Repo Repeatability (2:30–3:30)
Show why HarborForge tasks are trusted benchmarks, not brittle tests:
```bash
# Mutate patched Python AST regions inside Docker to verify suite sensitivity
uv run taskforge mutate generated_tasks/<task-id>

# Evaluate blind solver LLMs seeing ONLY instruction.md (zero test/solution leakage)
uv run taskforge benchmark generated_tasks -m gemini:gemini-2.5-flash -m groq:openai/gpt-oss-120b

# Demonstrate cross-repo repeatability on C++ (open-source-parsers/jsoncpp)
uv run taskforge analyze https://github.com/open-source-parsers/jsoncpp --ref 1.9.8 --no-verify-baseline
```

### Act 5 — Live HarborForge Inspector Dashboard (3:30–4:15)
Launch the local web dashboard:
```bash
uv run taskforge serve --port 8088
```
Open `http://127.0.0.1:8088` and walk through:
1. Top KPI strip (Generated Tasks, Matrix Validated, Orthogonal Dimensions, Mutant Kill Rate).
2. Complete Validation Matrix & Blind Multi-Model Evaluation leaderboard.
3. Per-task side-by-side Inspector tabs (`instruction.md`, `solution/patch.diff`, `tests/feature_tests`, `task.toml`, `environment/Dockerfile`, `tests/test.sh`).
