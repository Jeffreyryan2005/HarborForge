# Innodata AI Hackathon — Submission Reference (Team TwinTech)

Team: **Team TwinTech** | Members: **Jeffrey Ryan** & **Imaya Thillai S** (`imayathillai20@gmail.com`)  
Track: **Coding Task Factory** (`Harbor v0.25.x`)

---

## Hack2Skill Submission Form Copy

### Challenge
`Coding Task Factory`

### Prototype Brief *(under 1,024-char limit)*
```text
HarborForge is an automated coding task factory built on Harbor v0.25.x for Team TwinTech. Starting from a clean 40-character baseline commit of pallets/click, colinhacks/zod, or open-source-parsers/jsoncpp, it maps source AST symbols and baseline test node IDs, plans 5 orthogonal feature tasks across distinct modules (pairwise diversity 0.9968) while blocking bug fixes and upstream symbol collisions, and synthesizes instruction.md, surgical reference patches, and isolated verification suites using role-separated prompts and temporary git worktree preflight repairs. Every package is verified in Docker via harbor lint (5/5 pass), nop (0.0 across 562 baseline tests), oracle (1.0 with 6/6 feature tests passing and zero regressions), AST/patch mutation testing (15/15 mutants killed, 100%), LLM spec audits (5/5 pass), and blind multi-model benchmarking (93.33% vs 36.67%), inspectable through a CLI and FastAPI dashboard.
```

### Technology Stack Being Used *(under 1,024-char limit)*
```text
Python 3.12/3.13, Harbor v0.25.x (harbor==0.25.*), Docker Desktop (SHA-256 pinned python:3.12.8-slim-bookworm containers), pytest 9.0.2, Python AST and difflib mutation testing, Typer, Rich, Pydantic v2, FastAPI, Uvicorn, httpx, ruff, uv, Git worktrees, Gemini API (gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemini-flash-lite-latest), Groq fallback (openai/gpt-oss-120b), and adapters for TypeScript/vitest (zod) and C++/CMake/CTest (jsoncpp).
```

### GitHub Public Repository Link
`https://github.com/Jeffreyryan2005/HarborForge`

### Solution Deck File
- `docs/HarborForge_Solution_Deck.pptx` (10 slides, white background, embedded architecture/process/pillar figures and verified Harbor validation tables)

---

## Pre-Submission Checklist

- [x] 5 Harbor v0.25.x task packages generated under `generated_tasks/` for `pallets/click@8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)
- [x] Pairwise diversity index `0.9968` across 5 distinct `VariationDimension` axes and 5 disjoint modules
- [x] `harbor lint` passing for all 5 tasks
- [x] Harbor Docker `nop`: `5/5` return `0.0` (`0/6` F2P, `562/562` P2P)
- [x] Harbor Docker `oracle`: `5/5` return `1.0` (`6/6` F2P, `562/562` P2P)
- [x] Docker AST/patch mutation testing: `15/15` mutants killed (`100%`)
- [x] Spec completeness audits: `5/5` PASS
- [x] Blind multi-model benchmark (`reports/benchmark_results.json`): `gemini-3.5-flash-lite` (`93.33%`), `gemini-3.1-flash-lite` (`93.33%`), `gemini-flash-lite-latest` (`36.67%`)
- [x] Unit test suite (`11 passed`) and `ruff` checks clean
- [x] Repository pushed to `https://github.com/Jeffreyryan2005/HarborForge` on `main`
- [ ] Confirm GitHub repository visibility is Public
- [ ] Record demo walkthrough (`docs/DEMO_GUIDE.md`) and submit form with `docs/HarborForge_Solution_Deck.pptx`
