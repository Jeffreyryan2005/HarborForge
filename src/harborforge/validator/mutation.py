"""Automated AST & patch-level Mutation Testing Engine for Harbor task packages."""

from __future__ import annotations

import ast
import copy
import difflib
import subprocess
import tempfile
from pathlib import Path

from harborforge.models import MutantOutcome, MutationReport


def generate_python_mutants(
    base_files: dict[str, str],
    patched_files: dict[str, str],
) -> list[tuple[str, str, str, dict[str, str]]]:
    """Generate deterministic AST & hunk-level mutants on lines added/modified by the oracle patch.

    Returns list of (mutant_id, strategy, description, mutated_file_map).
    """
    mutants: list[tuple[str, str, str, dict[str, str]]] = [
        (
            "mutant-noop-revert",
            "full_revert",
            "Reverts all reference patch changes back to unmodified baseline.",
            dict(base_files),
        )
    ]

    if len(patched_files) > 1:
        keys = sorted(patched_files.keys())
        partial = dict(patched_files)
        partial[keys[-1]] = base_files.get(keys[-1], "")
        mutants.append(
            (
                "mutant-partial-file",
                "partial_patch",
                f"Drops implementation changes in {keys[-1]}.",
                partial,
            )
        )

    for rel, patched_code in sorted(patched_files.items()):
        if not rel.endswith(".py"):
            continue
        base_code = base_files.get(rel, "")
        for mid, strat, desc, new_src in _ast_mutate_changed_regions(rel, base_code, patched_code):
            mfiles = dict(patched_files)
            mfiles[rel] = new_src
            mutants.append((mid, strat, desc, mfiles))
            if len(mutants) >= 5:
                break
        if len(mutants) >= 5:
            break

    # Ensure at least 3 mutants even when AST mutations are scarce by adding a partial-line mutant
    if len(mutants) < 3 and patched_files:
        rel = min(patched_files.keys())
        base_lines = base_files.get(rel, "").splitlines()
        patch_lines = patched_files[rel].splitlines()
        if len(patch_lines) > len(base_lines) + 4:
            mid_idx = len(base_lines) + (len(patch_lines) - len(base_lines)) // 2
            mfiles = dict(patched_files)
            mfiles[rel] = "\n".join(patch_lines[:mid_idx]) + "\n"
            mutants.append(
                (
                    f"mutant-truncated-{Path(rel).stem}",
                    "partial_truncation",
                    f"Truncates second half of added implementation in {rel}.",
                    mfiles,
                )
            )

    return mutants[:5]


def _ast_mutate_changed_regions(
    rel: str,
    base_code: str,
    patched_code: str,
) -> list[tuple[str, str, str, str]]:
    """Produce targeted AST mutants inside functions/classes touched by the patch."""
    try:
        base_tree = ast.parse(base_code) if base_code else ast.Module(body=[], type_ignores=[])
        patched_tree = ast.parse(patched_code)
    except SyntaxError:
        return []

    def _fn_nodes(tree: ast.AST) -> dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]]:
        out: dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]] = {}

        def _visit(node: ast.AST, cls_stack: list[str]) -> None:
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.ClassDef):
                    _visit(child, [*cls_stack, child.name])
                elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    qual = f"{'.'.join(cls_stack)}.{child.name}" if cls_stack else child.name
                    out.setdefault(qual, []).append(child)
                    _visit(child, [*cls_stack, child.name])
                else:
                    _visit(child, cls_stack)

        _visit(tree, [])
        return out

    base_nodes = _fn_nodes(base_tree)
    base_dumps = {qual: {ast.dump(n) for n in nodes} for qual, nodes in base_nodes.items()}
    patched_nodes = _fn_nodes(patched_tree)
    base_lines_list = base_code.splitlines()
    patched_lines_list = patched_code.splitlines()
    matcher = difflib.SequenceMatcher(None, base_lines_list, patched_lines_list)
    changed_lines: set[int] = set()
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "insert"):
            changed_lines.update(range(j1 + 1, j2 + 1))

    changed_spans: list[tuple[int, int]] = []
    modified_existing: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef, ast.FunctionDef | ast.AsyncFunctionDef]] = []
    for qual, nodes in patched_nodes.items():
        for node in nodes:
            if (
                ast.dump(node) not in base_dumps.get(qual, set())
                and hasattr(node, "lineno")
                and getattr(node, "end_lineno", None)
            ):
                changed_spans.append((node.lineno, node.end_lineno or node.lineno))
                cand = base_nodes.get(qual, [])
                if len(cand) == 1 and getattr(cand[0], "end_lineno", None):
                    modified_existing.append((qual, cand[0], node))

    if not changed_spans and not changed_lines:
        return []

    def in_changed_span(node: ast.AST) -> bool:
        ln = getattr(node, "lineno", None)
        if ln is None:
            return False
        if changed_lines:
            return ln in changed_lines
        return any(s <= ln <= e for s, e in changed_spans)

    results: list[tuple[str, str, str, str]] = []

    tree_cmp = copy.deepcopy(patched_tree)
    flipped = False

    class _FlipCompare(ast.NodeTransformer):
        def visit_Compare(self, node: ast.Compare) -> ast.AST:
            nonlocal flipped
            if not flipped and in_changed_span(node) and node.ops:
                op = node.ops[0]
                swap = {
                    ast.Eq: ast.NotEq(),
                    ast.NotEq: ast.Eq(),
                    ast.In: ast.NotIn(),
                    ast.NotIn: ast.In(),
                    ast.Is: ast.IsNot(),
                    ast.IsNot: ast.Is(),
                    ast.Gt: ast.LtE(),
                    ast.Lt: ast.GtE(),
                }.get(type(op))
                if swap is not None:
                    node.ops[0] = swap
                    flipped = True
            return self.generic_visit(node)

    tree_cmp = _FlipCompare().visit(tree_cmp)
    if flipped:
        ast.fix_missing_locations(tree_cmp)
        results.append(
            (
                f"mutant-flip-cond-{Path(rel).stem}",
                "condition_inversion",
                f"Inverts a comparison operator inside modified logic of {rel}.",
                ast.unparse(tree_cmp) + "\n",
            )
        )

    tree_raise = copy.deepcopy(patched_tree)
    dropped_raise = False

    class _DropRaise(ast.NodeTransformer):
        def visit_Raise(self, node: ast.Raise) -> ast.AST:
            nonlocal dropped_raise
            if not dropped_raise and in_changed_span(node):
                dropped_raise = True
                return ast.Pass()
            return node

    tree_raise = _DropRaise().visit(tree_raise)
    if dropped_raise:
        ast.fix_missing_locations(tree_raise)
        results.append(
            (
                f"mutant-drop-raise-{Path(rel).stem}",
                "error_check_removal",
                f"Replaces an error raise with pass inside modified logic of {rel}.",
                ast.unparse(tree_raise) + "\n",
            )
        )

    tree_const = copy.deepcopy(patched_tree)
    mutated_const = False

    class _NegateConst(ast.NodeTransformer):
        def visit_Return(self, node: ast.Return) -> ast.AST:
            nonlocal mutated_const
            if (
                not mutated_const
                and in_changed_span(node)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, bool)
            ):
                node.value = ast.Constant(value=not node.value.value)
                mutated_const = True
            return node

    tree_const = _NegateConst().visit(tree_const)
    if mutated_const:
        ast.fix_missing_locations(tree_const)
        results.append(
            (
                f"mutant-negate-return-{Path(rel).stem}",
                "return_mutation",
                f"Negates a boolean return value in modified logic of {rel}.",
                ast.unparse(tree_const) + "\n",
            )
        )

    if len(results) < 2 and modified_existing:
        # Revert the longest modified existing method/hook back to its baseline body
        qual, base_fn, patched_fn = max(
            modified_existing,
            key=lambda triple: (triple[2].end_lineno or triple[2].lineno) - triple[2].lineno,
        )
        p_start, p_end = patched_fn.lineno - 1, (patched_fn.end_lineno or patched_fn.lineno)
        b_start, b_end = base_fn.lineno - 1, (base_fn.end_lineno or base_fn.lineno)
        reverted_lines = patched_lines_list[:p_start] + base_lines_list[b_start:b_end] + patched_lines_list[p_end:]
        safe_qual = qual.replace(".", "_")
        results.append(
            (
                f"mutant-revert-hook-{safe_qual}",
                "partial_hook_revert",
                f"Reverts modified method {qual} in {rel} back to baseline.",
                "\n".join(reverted_lines) + "\n",
            )
        )

    return results


def run_docker_mutation_suite(
    task_dir: Path,
    image_tag: str,
    timeout_sec: int = 180,
) -> MutationReport:
    """Run automated AST & hunk mutants inside the task Docker image against /tests/test.sh."""
    task_id = task_dir.name
    patch_file = task_dir / "solution" / "patch.diff"
    tests_dir = task_dir / "tests"
    patch_text = patch_file.read_text(encoding="utf-8")

    touched_files = sorted(
        {
            line[6:].strip()
            for line in patch_text.splitlines()
            if line.startswith("+++ b/") and line[6:].strip() != "/dev/null"
        }
    )

    with tempfile.TemporaryDirectory(prefix="hf-mut-") as tmpdir:
        tmp = Path(tmpdir)
        base_files: dict[str, str] = {}
        patched_files: dict[str, str] = {}
        for rel in touched_files:
            proc_b = subprocess.run(
                ["docker", "run", "--rm", image_tag, "sh", "-c", f"cat /app/{rel} 2>/dev/null || true"],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            base_files[rel] = proc_b.stdout

        sol_mount = str((task_dir / "solution").resolve())
        cat_cmd = " && ".join(f"echo '<<<FILE:{r}>>>' && cat /app/{r}" for r in touched_files)
        proc_p = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{sol_mount}:/solution:ro",
                image_tag,
                "bash",
                "-c",
                f"cd /app && git apply --whitespace=nowarn /solution/patch.diff && ({cat_cmd})",
            ],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        raw_out = proc_p.stdout
        for idx, rel in enumerate(touched_files):
            marker = f"<<<FILE:{rel}>>>\n"
            if marker in raw_out:
                after = raw_out.split(marker, 1)[1]
                if idx + 1 < len(touched_files):
                    next_m = f"<<<FILE:{touched_files[idx + 1]}>>>\n"
                    after = after.split(next_m, 1)[0]
                patched_files[rel] = after

        mutants = generate_python_mutants(base_files, patched_files)
        outcomes: list[MutantOutcome] = []

        for mid, strat, desc, mfiles in mutants:
            m_dir = tmp / mid
            m_dir.mkdir(parents=True, exist_ok=True)
            logs_dir = tmp / f"{mid}_logs"
            logs_dir.mkdir(parents=True, exist_ok=True)

            copy_cmds = []
            for idx, (rel, content) in enumerate(mfiles.items()):
                if content == "" and base_files.get(rel, "") == "":
                    copy_cmds.append(f"rm -f /app/{rel}")
                else:
                    f_host = m_dir / f"f_{idx}"
                    f_host.write_text(content, encoding="utf-8", newline="\n")
                    copy_cmds.append(
                        f"mkdir -p $(dirname /app/{rel}) && cp /mutant/f_{idx} /app/{rel}"
                    )
            script = " && ".join(copy_cmds) + " && bash /tests/test.sh"

            proc_m = subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "-v",
                    f"{tests_dir.resolve()}:/tests:ro",
                    "-v",
                    f"{m_dir.resolve()}:/mutant:ro",
                    "-v",
                    f"{logs_dir.resolve()}:/logs/verifier",
                    image_tag,
                    "bash",
                    "-c",
                    script,
                ],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
            )
            reward_file = logs_dir / "reward.txt"
            reward: float | None = None
            if reward_file.is_file():
                try:
                    reward = float(reward_file.read_text(encoding="utf-8").strip())
                except ValueError:
                    reward = None
            killed = reward is not None and reward < 1.0
            outcomes.append(
                MutantOutcome(
                    mutant_id=mid,
                    strategy=strat,
                    description=desc,
                    reward=reward,
                    killed=killed,
                    error=None if reward is not None else f"rc={proc_m.returncode}",
                )
            )

    killed_count = sum(1 for o in outcomes if o.killed)
    total = len(outcomes)
    return MutationReport(
        task_id=task_id,
        total_mutants=total,
        killed_mutants=killed_count,
        kill_rate=round(killed_count / total, 4) if total else 0.0,
        mutants=outcomes,
    )
