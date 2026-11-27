"""Role-separated feature synthesizer with surgical hunk editing and self-repair loop."""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, Field

from harborforge.adapters.base import RepoAdapter
from harborforge.analyzer.git_ops import compute_patch_diff, isolated_worktree
from harborforge.llm.client import LLMClient
from harborforge.llm.prompts import (
    IMPLEMENTER_SYSTEM_PROMPT,
    REPAIR_SYSTEM_PROMPT,
    SPEC_AUTHOR_SYSTEM_PROMPT,
    TEST_AUTHOR_SYSTEM_PROMPT,
)
from harborforge.models import FeatureBlueprint, Language, RepoCartography, SynthesizedTask


class _InstructionResponse(BaseModel):
    instruction_md: str


class SearchReplaceHunk(BaseModel):
    search: str = Field(description="Exact verbatim code snippet in the existing file.")
    replace: str = Field(description="Replacement code snippet.")


class FileEdit(BaseModel):
    path: str
    hunks: list[SearchReplaceHunk] = Field(default_factory=list)
    new_content: str | None = Field(
        default=None,
        description="Complete file content ONLY when creating a brand new file.",
    )


class ImplementationProposal(BaseModel):
    edits: list[FileEdit] = Field(min_length=1)


_SearchReplaceHunk = SearchReplaceHunk
_FileEdit = FileEdit
_ImplementationResponse = ImplementationProposal


class _TestSuiteResponse(BaseModel):
    feature_test_filename: str
    feature_test_code: str
    fail_to_pass_ids: list[str] = Field(min_length=1)


class _RepairResponse(BaseModel):
    edits: list[_FileEdit] = Field(default_factory=list)
    updated_feature_test_code: str | None = None


def _read_module_context(
    repo_dir: Path,
    rel_paths: list[str],
    blueprint: FeatureBlueprint | None = None,
    max_chars: int = 16_000,
) -> str:
    """Read target source files with relevance-ranked AST slicing within model token budgets."""
    import ast

    keywords: set[str] = set()
    if blueprint is not None:
        for txt in [blueprint.title, blueprint.summary, *blueprint.public_api_additions]:
            keywords.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", txt))
    keywords_lower = {k.lower() for k in keywords}

    # Process smaller target files first so full context is preserved for compact modules,
    # leaving remaining budget cleanly for large monolith modules (e.g. core.py).
    existing_files: list[tuple[str, str]] = []
    for rel in rel_paths:
        p = repo_dir / rel
        if p.is_file():
            existing_files.append((rel, p.read_text(encoding="utf-8", errors="replace")))
    existing_files.sort(key=lambda item: len(item[1]))

    chunks: list[str] = []
    total = 0
    remaining_files = len(existing_files)
    for rel, text in existing_files:
        remaining_budget = max(2500, max_chars - total)
        per_file_budget = max(3500, remaining_budget // max(1, remaining_files))
        # Let small-to-medium files fit completely when budget permits without starving other files
        small_threshold = min(remaining_budget, max(per_file_budget, 22_000 if max_chars >= 30_000 else 6_000))
        remaining_files -= 1

        if len(text) <= small_threshold:
            snippet = text
        elif rel.endswith(".py"):
            lines = text.splitlines()
            snippet_parts = ["\n".join(lines[:45])]
            core_hooks = {
                "__init__", "invoke", "parse_args", "make_context", "get_command",
                "list_commands", "add_command", "format_help", "format_help_text",
                "format_options", "format_usage", "format_epilog", "type_cast_value",
                "convert", "get_metavar", "to_info_dict", "handle_parse_result",
                "call_on_close", "command", "group",
            }
            try:
                tree = ast.parse(text)
                scored_classes: list[tuple[int, ast.ClassDef, list[ast.FunctionDef | ast.AsyncFunctionDef]]] = []
                for node in tree.body:
                    if isinstance(node, ast.ClassDef):
                        cls_score = 3 if any(k in node.name.lower() for k in keywords_lower) else 0
                        matching_methods = [
                            m
                            for m in node.body
                            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                            and not (
                                len(m.body) == 1
                                and isinstance(m.body[0], ast.Expr)
                                and isinstance(m.body[0].value, ast.Constant)
                                and m.body[0].value.value is Ellipsis
                            )
                            and (any(k in m.name.lower() for k in keywords_lower) or m.name in core_hooks)
                        ]
                        total_score = cls_score + len(matching_methods)
                        if cls_score or matching_methods:
                            scored_classes.append((total_score, node, matching_methods))
                scored_classes.sort(key=lambda item: item[0], reverse=True)

                for _, node, matching_methods in scored_classes:
                    hdr_end = min(node.lineno + 18, (node.body[0].lineno if node.body else node.lineno + 10))
                    cls_block = [f"# --- class {node.name} (L{node.lineno}-{node.end_lineno}) ---", "\n".join(lines[node.lineno - 1 : hdr_end])]
                    targets = matching_methods[:8] if matching_methods else [
                        m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                    ][:4]
                    for m in targets:
                        m_end = getattr(m, "end_lineno", m.lineno + 40) or (m.lineno + 40)
                        cls_block.append("\n".join(lines[m.lineno - 1 : min(m_end, m.lineno + 55)]))
                    block = "\n    # ...\n".join(cls_block)
                    if sum(len(s) for s in snippet_parts) + len(block) < per_file_budget:
                        snippet_parts.append(block)
                for node in tree.body:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                        k in node.name.lower() for k in keywords_lower
                    ):
                        end_ln = getattr(node, "end_lineno", node.lineno + 45) or (node.lineno + 45)
                        block = f"# --- lines {node.lineno}-{end_ln} ---\n" + "\n".join(lines[node.lineno - 1 : min(end_ln, node.lineno + 70)])
                        if sum(len(s) for s in snippet_parts) + len(block) < per_file_budget:
                            snippet_parts.append(block)
            except SyntaxError:
                snippet_parts.append("\n".join(lines[-80:]))
            snippet = "\n\n".join(snippet_parts)
        else:
            snippet = text[:per_file_budget] + "\n... [truncated]"

        chunks.append(f"=== FILE: {rel} ===\n{snippet}")
        total += len(snippet)
        if total >= max_chars:
            break
    return "\n\n".join(chunks)


def _replace_with_ws_fallback(content: str, search: str, replace: str) -> tuple[str, bool]:
    """Replace *search*, with trailing-whitespace and uniform-indent normalization fallbacks."""
    if search in content:
        return content.replace(search, replace, 1), True

    content_lines = content.splitlines(keepends=True)
    search_lines = [ln.rstrip() for ln in search.splitlines()]
    if not search_lines:
        return content, False

    n = len(search_lines)
    for i in range(len(content_lines) - n + 1):
        window = [content_lines[i + j].rstrip("\r\n").rstrip() for j in range(n)]
        if window == search_lines:
            repl_text = replace if replace.endswith("\n") or i + n == len(content_lines) else replace + "\n"
            new_content = "".join(content_lines[:i]) + repl_text + "".join(content_lines[i + n :])
            return new_content, True

    # Uniform leading-indentation delta fallback for nested Python methods
    stripped_search = [ln.strip() for ln in search.splitlines()]
    for i in range(len(content_lines) - n + 1):
        window_raw = [content_lines[i + j].rstrip("\r\n") for j in range(n)]
        if [ln.strip() for ln in window_raw] == stripped_search:
            src_ind = next((len(ln) - len(ln.lstrip(" ")) for ln in search.splitlines() if ln.strip()), 0)
            dst_ind = next((len(ln) - len(ln.lstrip(" ")) for ln in window_raw if ln.strip()), 0)
            delta = dst_ind - src_ind
            adj_lines: list[str] = []
            for rln in replace.splitlines():
                if not rln.strip():
                    adj_lines.append("")
                elif delta >= 0:
                    adj_lines.append((" " * delta) + rln)
                else:
                    cut = min(-delta, len(rln) - len(rln.lstrip(" ")))
                    adj_lines.append(rln[cut:])
            repl_text = "\n".join(adj_lines) + "\n"
            new_content = "".join(content_lines[:i]) + repl_text + "".join(content_lines[i + n :])
            return new_content, True
    return content, False


def apply_edits_to_file_map(
    files: dict[str, str],
    edits: list[FileEdit],
) -> tuple[dict[str, str], list[str]]:
    """Apply surgical hunks or new files against an in-memory `{rel_path: content}` map."""
    updated = dict(files)
    errors: list[str] = []
    for edit in edits:
        if "test" in Path(edit.path).parts:
            continue
        if edit.new_content is not None and not edit.hunks:
            updated[edit.path] = edit.new_content.replace("\r\n", "\n")
            continue
        if edit.path not in updated:
            errors.append(f"Target file not found for hunk edit: {edit.path}")
            continue
        content = updated[edit.path].replace("\r\n", "\n")
        for idx, h in enumerate(edit.hunks):
            search_norm = h.search.replace("\r\n", "\n")
            replace_norm = h.replace.replace("\r\n", "\n")
            content, matched = _replace_with_ws_fallback(content, search_norm, replace_norm)
            if not matched:
                errors.append(
                    f"Hunk #{idx + 1} in {edit.path} did not match verbatim: {search_norm[:100]!r}"
                )
        updated[edit.path] = content
    return updated, errors


def _apply_edits_to_worktree(
    worktree: Path,
    edits: list[FileEdit],
    prior_patched: dict[str, str] | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Apply edits against base commit OR prior patched snapshot per file cleanly."""
    seed: dict[str, str] = {}
    all_paths = {e.path for e in edits} | set((prior_patched or {}).keys())
    for rel in all_paths:
        ep = worktree / rel
        if ep.is_file():
            seed[rel] = ep.read_text(encoding="utf-8", errors="replace")

    updated = dict(prior_patched) if prior_patched is not None else dict(seed)
    errors: list[str] = []
    for edit in edits:
        if "test" in Path(edit.path).parts:
            continue
        if edit.new_content is not None and not edit.hunks:
            updated[edit.path] = edit.new_content.replace("\r\n", "\n")
            continue
        base_txt = seed.get(edit.path)
        curr_txt = (prior_patched or {}).get(edit.path)
        if base_txt is None and curr_txt is None:
            errors.append(f"Target file not found for hunk edit: {edit.path}")
            continue

        # Try applying cleanly to prior_patched first if LLM gave an incremental fix,
        # otherwise apply cumulatively against unmodified base_txt.
        chosen_errs: list[str] = []
        chosen_content = base_txt or ""
        if curr_txt is not None and curr_txt != base_txt:
            sub_curr, err_curr = apply_edits_to_file_map({edit.path: curr_txt}, [edit])
            if not err_curr:
                chosen_content, chosen_errs = sub_curr[edit.path], []
            else:
                sub_base, err_base = apply_edits_to_file_map({edit.path: base_txt or ""}, [edit])
                chosen_content, chosen_errs = sub_base[edit.path], err_base
        else:
            sub_base, err_base = apply_edits_to_file_map({edit.path: base_txt or ""}, [edit])
            chosen_content, chosen_errs = sub_base[edit.path], err_base

        errors.extend(chosen_errs)
        updated[edit.path] = chosen_content

    for rel, content in updated.items():
        if "test" in Path(rel).parts:
            continue
        ep = worktree / rel
        ep.parent.mkdir(parents=True, exist_ok=True)
        ep.write_text(content, encoding="utf-8", newline="\n")
    return errors, updated


def synthesize_task(
    blueprint: FeatureBlueprint,
    cartography: RepoCartography,
    adapter: RepoAdapter,
    repo_dir: Path,
    llm: LLMClient,
    *,
    max_repairs: int = 3,
) -> SynthesizedTask:
    """Synthesize instruction.md, reference patch, and feature tests with repair loop."""
    context_files = list(dict.fromkeys(blueprint.target_modules))
    if (
        cartography.language == Language.PYTHON
        and (repo_dir / "src/click/__init__.py").is_file()
        and "src/click/__init__.py" not in context_files
    ):
        context_files.append("src/click/__init__.py")
    ctx_budget = 8_500 if llm.provider == "groq" else 36_000
    module_ctx = _read_module_context(
        repo_dir, context_files, blueprint=blueprint, max_chars=ctx_budget
    )

    spec_prompt = (
        f"Repository: {cartography.repo_slug} ({cartography.language.value})\n"
        f"Blueprint:\n{blueprint.model_dump_json(indent=2)}\n\n"
        "Relevant existing module signatures:\n"
        + "\n".join(
            f"- {m.rel_path}: {[s.signature for s in m.symbols[:20]]}"
            for m in cartography.modules
            if m.rel_path in context_files
        )
    )
    instr_resp = llm.complete_json(SPEC_AUTHOR_SYSTEM_PROMPT, spec_prompt, _InstructionResponse)
    instruction_md = instr_resp.instruction_md.strip()

    instr_for_impl = instruction_md[:4500] if llm.provider == "groq" else instruction_md
    impl_prompt = (
        f"Instruction specification (`instruction.md`):\n{instr_for_impl}\n\n"
        f"Target repository files:\n{module_ctx}\n\n"
        "Return JSON with surgical `edits` (`path` + `hunks` list of exact `search`/`replace` blocks)."
    )
    impl_resp = llm.complete_json(IMPLEMENTER_SYSTEM_PROMPT, impl_prompt, _ImplementationResponse)

    sample_limit = 1500 if llm.provider == "groq" else 3500
    instr_limit = 4500 if llm.provider == "groq" else 16000
    sample_test = ""
    if cartography.baseline_test_files:
        tf = repo_dir / cartography.baseline_test_files[0]
        if tf.is_file():
            sample_test = tf.read_text(encoding="utf-8", errors="replace")[:sample_limit]
    test_slug = blueprint.task_id.replace("-", "_")
    ext_map = {
        Language.PYTHON: ".py",
        Language.TYPESCRIPT: ".test.ts",
        Language.CPP: ".cpp",
    }
    expected_test_name = f"test_{test_slug}{ext_map[cartography.language]}"
    test_prompt = (
        f"Repository: {cartography.repo_slug} ({cartography.language.value}, "
        f"runner: {cartography.test_runner.value})\n"
        f"Instruction specification:\n{instruction_md[:instr_limit]}\n\n"
        f"Example existing test style ({cartography.baseline_test_files[:1]}):\n{sample_test}\n\n"
        f"Create a standalone new feature test file named `{expected_test_name}` "
        "with at least 6 thorough deterministic tests, and list all exact `fail_to_pass_ids`."
    )
    test_resp = llm.complete_json(TEST_AUTHOR_SYSTEM_PROMPT, test_prompt, _TestSuiteResponse)

    repair_attempts = 0
    patch_diff = ""
    f2p_ids = test_resp.fail_to_pass_ids
    test_filename = Path(test_resp.feature_test_filename).name
    test_code = test_resp.feature_test_code
    edits = impl_resp.edits
    staged_rel = adapter.feature_test_target_path(cartography, test_filename)

    preflight_passed = False
    patched_snapshot: dict[str, str] | None = None
    pending_edits = list(edits)
    for attempt in range(max_repairs + 1):
        print(f"  -> worktree preflight check (attempt {attempt + 1}/{max_repairs + 1})...", flush=True)
        with isolated_worktree(repo_dir, cartography.base_commit) as wt_nop:
            tpath = wt_nop / staged_rel
            tpath.parent.mkdir(parents=True, exist_ok=True)
            tpath.write_text(test_code, encoding="utf-8", newline="\n")
            _nop_ok, nop_res, nop_out = adapter.run_local_tests(wt_nop, staged_rel)
            leaked_f2p = [tid for tid, st in nop_res.items() if st == "passed"]

        with isolated_worktree(repo_dir, cartography.base_commit) as wt_oracle:
            hunk_errors, next_snapshot = _apply_edits_to_worktree(
                wt_oracle, pending_edits, patched_snapshot
            )
            if not hunk_errors:
                patched_snapshot = next_snapshot
                pending_edits = []
            patch_diff = compute_patch_diff(wt_oracle)

            tpath = wt_oracle / staged_rel
            tpath.parent.mkdir(parents=True, exist_ok=True)
            tpath.write_text(test_code, encoding="utf-8", newline="\n")
            ora_feat_ok, ora_res, ora_out = adapter.run_local_tests(wt_oracle, staged_rel)
            discovered_f2p = sorted(tid for tid in ora_res if tid.startswith(f"{staged_rel}::"))
            if discovered_f2p:
                f2p_ids = discovered_f2p
            f2p_failed = [tid for tid in f2p_ids if ora_res.get(tid) != "passed"]

            # Run full regression suite only once feature tests themselves pass cleanly
            if not hunk_errors and not f2p_failed and ora_feat_ok and bool(f2p_ids):
                ora_ok, full_res, full_out = adapter.run_local_tests(wt_oracle)
                if full_res:
                    ora_res.update(full_res)
                if full_out:
                    ora_out = full_out
            else:
                ora_ok = False

        reg_failed = [
            tid
            for tid, st in ora_res.items()
            if not tid.startswith(f"{staged_rel}::") and st in ("failed", "error")
        ]

        print(
            f"    -> preflight #{attempt + 1}: hunk_errs={len(hunk_errors)}, "
            f"nop_leaked={len(leaked_f2p)}, f2p_fail={len(f2p_failed)}, reg_fail={len(reg_failed)}",
            flush=True,
        )
        if (
            not hunk_errors
            and not leaked_f2p
            and not f2p_failed
            and not reg_failed
            and ora_ok
            and bool(f2p_ids)
        ):
            preflight_passed = True
            break

        if attempt == max_repairs:
            break

        repair_attempts += 1
        is_groq = llm.provider == "groq"
        repair_ctx_limit = 3500 if is_groq else 28_000
        test_limit = 3000 if is_groq else 12000
        out_limit = 1800 if is_groq else 6000
        instr_lim = 1600 if is_groq else 4000
        diff_lim = 1800 if is_groq else 4000
        exact_windows = ""
        if hunk_errors:
            win_chunks: list[str] = []
            max_win = 3 if is_groq else 6
            span_after = 18 if is_groq else 30
            for ed in pending_edits or edits:
                fp = repo_dir / ed.path
                if not fp.is_file():
                    continue
                flines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
                for h in ed.hunks:
                    toks = [t for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", h.search) if t not in {"self", "None", "True", "False", "return"}]
                    for tok in toks[:2]:
                        hit_idx = next(
                            (i for i, ln in enumerate(flines) if re.search(rf"\b(?:def|class)\s+{re.escape(tok)}\b", ln)),
                            next((i for i, ln in enumerate(flines) if tok in ln), -1),
                        )
                        if hit_idx >= 0:
                            lo, hi = max(0, hit_idx - 5), min(len(flines), hit_idx + span_after)
                            win_chunks.append(f"# {ed.path} L{lo + 1}-L{hi} (matched '{tok}'):\n" + "\n".join(flines[lo:hi]))
                        if len(win_chunks) >= max_win:
                            break
            if win_chunks:
                exact_windows = "\nExact verbatim file excerpts around failed hunk targets:\n" + "\n\n".join(win_chunks[:max_win]) + "\n"
        leak_note = (
            f"\nCRITICAL: These tests PASSED on the unmodified base repo and MUST be rewritten or removed "
            f"inside `updated_feature_test_code` so every test exercises the new feature and FAILS on `nop`: {leaked_f2p}\n"
            if leaked_f2p
            else ""
        )
        orig_ctx_block = "" if (is_groq and exact_windows) else f"Original source context:\n{module_ctx[:repair_ctx_limit]}\n\n"
        repair_prompt = (
            f"Specification:\n{instruction_md[:instr_lim]}\n\n"
            f"Hunk apply errors: {hunk_errors}\n"
            f"{exact_windows[:3200 if is_groq else 16000]}"
            f"nop leaked passing feature tests (must all fail on base): {leaked_f2p}\n"
            f"{leak_note}"
            f"nop output tail:\n{nop_out[-600:]}\n"
            f"oracle failing feature tests: {f2p_failed}\n"
            f"oracle regression failures: {reg_failed[:15]}\n"
            f"oracle test output (exact tracebacks):\n{ora_out[-out_limit:]}\n\n"
            f"Current patch_diff:\n{patch_diff[:diff_lim]}\n\n"
            f"Current feature test file ({test_filename}):\n{test_code[:test_limit]}\n\n"
            f"{orig_ctx_block}"
            "Return corrected SHORT surgical `edits` (3-15 line `search`/`replace` hunks from original source) "
            "and/or `updated_feature_test_code` if a test expectation was buggy or leaked on nop."
        )
        rep = llm.complete_json(REPAIR_SYSTEM_PROMPT, repair_prompt, _RepairResponse)
        if rep.edits:
            edits = rep.edits
            pending_edits = list(rep.edits)
        if rep.updated_feature_test_code:
            test_code = rep.updated_feature_test_code

    p2p_ids = list(cartography.baseline_test_node_ids)
    normalized_f2p = [_normalize_nodeid(tid, staged_rel) for tid in f2p_ids]

    return SynthesizedTask(
        blueprint=blueprint,
        instruction_md=instruction_md,
        patch_diff=patch_diff,
        feature_test_filename=test_filename,
        feature_test_code=test_code,
        fail_to_pass_ids=normalized_f2p,
        pass_to_pass_ids=p2p_ids,
        repair_attempts=repair_attempts,
        preflight_passed=preflight_passed,
        model_used=f"{llm.provider}:{llm.model}",
    )


def _normalize_nodeid(nodeid: str, staged_rel: str) -> str:
    if "::" in nodeid:
        _, rest = nodeid.split("::", 1)
        return f"{staged_rel}::{rest}"
    if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", nodeid):
        return f"{staged_rel}::{nodeid}"
    return nodeid
