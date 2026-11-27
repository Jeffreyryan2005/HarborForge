# Innodata AI Hackathon — Hack2Skill Submission Guide & Ready-to-Paste Copy

> **Team TwinTech** | **Jeffrey Ryan** & **Imaya Thillai S** (`imayathillai20@gmail.com`)  
> **Challenge Track**: Coding Task Factory (`Harbor v0.25.x`)

---

## 1. Exact Hack2Skill Form Field Values

### Challenge Selection
- **Coding Task Factory**

### Prototype Brief *(882 / 1024 characters)*
```text
HarborForge is an automated, mutation-tested Coding Task Factory built on Harbor v0.25.x (Team TwinTech). Given any pinned baseline commit of pallets/click, colinhacks/zod, or open-source-parsers/jsoncpp, it runs a 4-stage pipeline: (1) AST Repo Cartographer indexes source symbols and baseline pass_to_pass tests; (2) Orthogonal Variation Engine enforces distinct architectural dimensions (pairwise diversity 0.9968) and blocks bugfix framing or upstream symbol duplication; (3) Role-separated LLM synthesis (Spec Author, Implementer, Test Author, Worktree Repair Loop) builds leak-free tasks; (4) Quadruple-Gate Docker validation verifies harbor lint PASS, nop=0.0 (562/562 P2P), oracle=1.0 (6/6 F2P, 562/562 P2P), 15/15 AST/patch mutants killed (100%), 5/5 blind LLM Spec Audits PASS, and blind multi-model benchmarking (93.33% vs 36.67%) plus a FastAPI Inspector UI.
```

### Technology Stack being used *(482 / 1024 characters)*
```text
Python 3.12/3.13, Harbor v0.25.x (harbor==0.25.*), Docker Desktop (SHA-256 pinned python:3.12.8-slim-bookworm Linux containers), pytest 9.0.2, Python AST & difflib mutation testing, Typer, Rich, Pydantic v2, FastAPI, Uvicorn, httpx, ruff, uv, Git worktrees, Gemini API (gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemini-flash-lite-latest), Groq fallback (openai/gpt-oss-120b), and multi-repo adapters for TypeScript/vitest (zod) & C++/CMake/CTest (jsoncpp).
```

### GitHub Public Repository Link
- `https://github.com/Jeffreyryan2005/HarborForge`

### Solution Deck to Upload
- [HarborForge_Solution_Deck.pptx](HarborForge_Solution_Deck.pptx) *(generated in `docs/HarborForge_Solution_Deck.pptx`, 10 slides with embedded architecture/process/pillar diagrams + verified Harbor/mutation/blind-benchmark tables; export/upload as `.pptx` or `.pdf` as required by Hack2Skill upload box)*

### Demo Video Recording Script
- Follow [DEMO_GUIDE.md](DEMO_GUIDE.md) (3–5 minutes): covers `taskforge analyze`, `taskforge plan`, live `harbor lint` + `harbor run -a nop/oracle`, `taskforge mutate`, `taskforge benchmark`, and the FastAPI Inspector UI (`uv run taskforge serve --port 8088` + `reports/final_matrix.html`).

---

## 2. Final Verification Checklist Before Clicking Submit

- [x] **5 Orthogonal Tasks generated for `pallets/click@8.5.1`** (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)
- [x] **Pairwise Diversity**: `0.9968` across 5 distinct `VariationDimension` axes and 5 disjoint Click modules
- [x] **Harbor Lint (`harbor==0.25.*`)**: `5/5 PASS`, canary GUIDs & zero prompt/test leakage verified
- [x] **Harbor Docker `nop` trials**: `5/5 reward = 0.0` (`0/6 F2P`, `562/562 P2P`)
- [x] **Harbor Docker `oracle` trials**: `5/5 reward = 1.0` (`6/6 F2P`, `562/562 P2P`)
- [x] **Docker AST & Patch Mutation Testing**: `15/15 mutants killed (100%)`
- [x] **LLM Spec Completeness Audit**: `5/5 PASS` (zero ambiguity notes)
- [x] **Blind Multi-Model Evaluation**: `gemini-3.5-flash-lite` (`93.33%`), `gemini-3.1-flash-lite` (`93.33%`), `gemini-flash-lite-latest` (`36.67%`)
- [x] **Unit Suite & Linter**: `11 passed`, `ruff` clean
- [ ] **GitHub Push**: Push local `main` branch in `C:\Users\user\Desktop\Innodata` to `https://github.com/Jeffreyryan2005/HarborForge` and confirm repo visibility is **Public**
- [ ] **Record & Upload Demo Video** (`docs/DEMO_GUIDE.md`) and submit on Hack2Skill
