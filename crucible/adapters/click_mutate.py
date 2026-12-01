"""Mutation operators for Python source, applied to the lines a patch adds.

Mutants are made by editing the source text at the node's position, never by
unparsing the tree, so a mutant differs from the reference in one fragment
and nothing else.
"""

from __future__ import annotations

import ast
import difflib
import random
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from crucible.adapters.base import Mutant
from crucible.gates._scoring import added_lines, parse_patch

# (regex matching the operator token between two operands, replacement text)
_COMPARE: dict[type, tuple[str, str]] = {
    ast.Lt: (r"<(?!=)", "<="),
    ast.LtE: (r"<=", "<"),
    ast.Gt: (r">(?!=)", ">="),
    ast.GtE: (r">=", ">"),
    ast.Eq: (r"==", "!="),
    ast.NotEq: (r"!=", "=="),
    ast.Is: (r"\bis\b(?!\s+not\b)", "is not"),
    ast.IsNot: (r"\bis\s+not\b", "is"),
    ast.In: (r"\bin\b", "not in"),
    ast.NotIn: (r"\bnot\s+in\b", "in"),
}
_BOOL = {ast.And: (r"\band\b", "or"), ast.Or: (r"\bor\b", "and")}
_SIMPLE_STMTS = (
    ast.Expr,
    ast.Assign,
    ast.AugAssign,
    ast.AnnAssign,
    ast.Raise,
    ast.Assert,
    ast.Delete,
)

# an edit: (start offset, end offset, replacement bytes, operator, short description)
Edit = tuple[int, int, bytes, str, str]


class _Source:
    """Byte offsets of ast positions (col_offset counts UTF-8 bytes)."""

    def __init__(self, text: str) -> None:
        self.data = text.encode()
        self.starts = [0]
        for i, b in enumerate(self.data):
            if b == 10:
                self.starts.append(i + 1)

    def off(self, line: int, col: int) -> int:
        return self.starts[line - 1] + col

    def span(self, node: ast.AST) -> tuple[int, int]:
        return self.off(node.lineno, node.col_offset), self.off(
            node.end_lineno, node.end_col_offset
        )

    def text(self, a: int, b: int) -> str:
        return self.data[a:b].decode(errors="replace")

    def line_text(self, line: int) -> str:
        end = self.starts[line] - 1 if line < len(self.starts) else len(self.data)
        return self.text(self.starts[line - 1], end).strip()


def _skipped(tree: ast.AST) -> set[int]:
    """ids of nodes that must not be mutated: annotations and docstrings."""
    skip: set[int] = set()

    def mark(node: ast.AST | None) -> None:
        if node is not None:
            skip.update(id(n) for n in ast.walk(node))

    for n in ast.walk(tree):
        if isinstance(
            n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)
        ):
            body = n.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(getattr(body[0].value, "value", None), str)
            ):
                mark(body[0])
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            mark(n.returns)
            for a in [
                *n.args.posonlyargs,
                *n.args.args,
                *n.args.kwonlyargs,
                n.args.vararg,
                n.args.kwarg,
            ]:
                mark(a.annotation if a else None)
        elif isinstance(n, ast.AnnAssign):
            mark(n.annotation)
    return skip


def _op_between(
    src: _Source, left: ast.AST, right: ast.AST, pattern: str
) -> tuple[int, int] | None:
    a, b = src.span(left)[1], src.span(right)[0]
    m = re.search(pattern, src.text(a, b))
    if not m:
        return None
    pre = len(src.text(a, b)[: m.start()].encode())
    return a + pre, a + pre + len(m.group(0).encode())


def _edits(src: _Source, tree: ast.AST, lines: set[int]) -> list[Edit]:
    skip = _skipped(tree)
    out: list[Edit] = []

    def add(a: int, b: int, new: str, op: str, desc: str) -> None:
        out.append((a, b, new.encode(), op, desc))

    for n in ast.walk(tree):
        if id(n) in skip or getattr(n, "lineno", None) not in lines:
            continue
        if isinstance(n, ast.Compare):
            operands = [n.left, *n.comparators]
            for i, op in enumerate(n.ops):
                pat, new = _COMPARE[type(op)]
                if span := _op_between(src, operands[i], operands[i + 1], pat):
                    old = src.text(*span)
                    add(*span, new, "flip-compare", f"`{old}` -> `{new}`")
        elif isinstance(n, ast.BoolOp):
            pat, new = _BOOL[type(n.op)]
            for left, right in zip(n.values, n.values[1:], strict=False):
                if span := _op_between(src, left, right, pat):
                    add(*span, new, "and-or", f"`{src.text(*span)}` -> `{new}`")
        elif isinstance(n, (ast.If, ast.While, ast.IfExp)):
            a, b = src.span(n.test)
            cond = src.text(a, b)
            add(a, b, f"not ({cond})", "negate-if", f"`{cond}` -> `not ({cond})`")
            if isinstance(n, ast.If):  # the branch is never taken
                add(a, b, "False", "branch-never", f"`{cond}` -> `False`")
        elif isinstance(n, ast.Constant) and type(n.value) is int:
            a, b = src.span(n)
            for op, new in (("const+1", n.value + 1), ("const*2", n.value * 2)):
                add(a, b, str(new), op, f"`{n.value}` -> `{new}`")
        elif isinstance(n, ast.Return) and n.value is not None:
            if not (isinstance(n.value, ast.Constant) and n.value.value is None):
                a, b = src.span(n.value)
                add(
                    a,
                    b,
                    "None",
                    "return-none",
                    f"`return {src.text(a, b)}` -> `return None`",
                )
        elif isinstance(n, ast.Dict) and len(n.values) >= 2:
            for v1, v2 in zip(n.values, n.values[1:], strict=False):
                (a1, b1), (a2, b2) = src.span(v1), src.span(v2)
                t1, t2 = src.text(a1, b1), src.text(a2, b2)
                if t1 != t2 and "\n" not in t1 + t2:
                    # one edit spanning both values: the text between them stays
                    between = src.text(b1, a2)
                    add(
                        a1,
                        b2,
                        t2 + between + t1,
                        "swap-dict-values",
                        f"swap `{t1}` and `{t2}`",
                    )
        if isinstance(n, _SIMPLE_STMTS) and not (
            isinstance(n, ast.AnnAssign) and n.value is None
        ):
            a, b = src.span(n)
            add(a, b, "pass", "delete-statement", f"delete `{src.text(a, b)[:60]}`")
    return out


def _udiff(old: str, new: str, path: str, new_file: bool) -> str:
    a = old.splitlines(keepends=True)
    b = new.splitlines(keepends=True)
    out = difflib.unified_diff(
        a, b, "/dev/null" if new_file else f"a/{path}", f"b/{path}", n=3, lineterm="\n"
    )
    lines = []
    for ln in out:
        lines.append(
            ln if ln.endswith("\n") else ln + "\n\\ No newline at end of file\n"
        )
    return "".join(lines)


def _baseline_texts(
    patched: Path, patch: str, paths: list[str]
) -> dict[str, str | None]:
    """File contents before the patch, by reverse-applying it to a copy."""
    with tempfile.TemporaryDirectory(prefix="crucible-base-") as tmp:
        root = Path(tmp)
        for p in paths:
            if (patched / p).exists():
                (root / p).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(patched / p, root / p)
        (root / ".crucible.patch").write_text(patch)
        r = subprocess.run(
            ["git", "apply", "-R", "--whitespace=nowarn", ".crucible.patch"],
            cwd=root,
            capture_output=True,
            text=True,
        )
        if r.returncode != 0:
            raise RuntimeError(
                f"reference patch does not reverse-apply: {r.stderr[:200]}"
            )
        return {
            p: (root / p).read_text() if (root / p).exists() else None for p in paths
        }


def mutants_for_patch(
    patched_checkout: Path,
    patch: str,
    max_mutants: int,
    seed: int,
    source_dirs: list[str],
) -> list[Mutant]:
    """Mutants of the lines `patch` adds, each as a full diff from the baseline."""
    added: dict[str, set[int]] = {}
    for path, no, _ in added_lines(patch):
        if path.endswith(".py") and any(
            path.startswith(d.rstrip("/") + "/") for d in source_dirs
        ):
            added.setdefault(path, set()).add(no)

    touched = sorted({f.path for f in parse_patch(patch)})
    base = _baseline_texts(patched_checkout, patch, touched)
    whole = {
        p: (patched_checkout / p).read_text()
        for p in touched
        if (patched_checkout / p).exists()
    }
    ref_diff = {
        p: _udiff(base[p] or "", whole[p], p, base[p] is None)
        for p in whole
        if base[p] != whole[p]
    }

    candidates: list[
        tuple[str, int, int, str, str, str]
    ] = []  # file, line, start, operator, desc, text
    seen: set[tuple[str, str]] = set()
    for path in sorted(added):
        text = whole[path]
        tree = ast.parse(text)
        src = _Source(text)
        for a, b, new, op, desc in sorted(
            _edits(src, tree, added[path]), key=lambda e: (e[0], e[3], e[4])
        ):
            mutated = (src.data[:a] + new + src.data[b:]).decode()
            if mutated == text or (path, mutated) in seen:
                continue
            try:
                compile(mutated, path, "exec")
            except (SyntaxError, ValueError):
                continue
            seen.add((path, mutated))
            line = src.data[:a].count(b"\n") + 1
            candidates.append(
                (
                    path,
                    line,
                    a,
                    op,
                    f"line {line} ({op}): {desc} in `{src.line_text(line)}`",
                    mutated,
                )
            )

    picked = (
        random.Random(seed).sample(candidates, max_mutants)
        if len(candidates) > max_mutants
        else list(candidates)
    )
    picked.sort(key=lambda c: (c[0], c[2], c[3]))
    out = []
    for i, (path, line, _, op, desc, mutated) in enumerate(picked, 1):
        diffs = {
            **ref_diff,
            path: _udiff(base[path] or "", mutated, path, base[path] is None),
        }
        out.append(
            Mutant(
                f"m{i:03d}",
                op,
                path,
                line,
                desc,
                "".join(diffs[p] for p in sorted(diffs)),
            )
        )
    return out
