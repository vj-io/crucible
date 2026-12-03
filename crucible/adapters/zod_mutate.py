"""Mutation operators for TypeScript, applied to the lines a patch adds.

Every mutant replaces one token, or one balanced token span, of the patched
file with text of the same syntactic kind (an operator by an operator, an
expression by an expression, a statement by an empty statement), so it parses
whenever the reference does. Type declarations, generic arguments and
annotations are left alone: a mutant there changes no runtime behaviour.
"""

from __future__ import annotations

import bisect
import random
from pathlib import Path

from crucible.adapters.base import Mutant
from crucible.adapters.click_mutate import _baseline_texts, _udiff
from crucible.adapters.zod_lang import TEST_GLOBS, Token, code_tokens
from crucible.gates._scoring import added_lines, parse_patch

_COMPARE = {
    "<": "<=",
    "<=": "<",
    ">": ">=",
    ">=": ">",
    "===": "!==",
    "!==": "===",
    "==": "!=",
    "!=": "==",
}
_ARITH = {"+": "-", "-": "+", "*": "/", "/": "*", "%": "*", "+=": "-=", "-=": "+="}
_LOGIC = {"&&": "||", "||": "&&"}
_BOOL = {"true": "false", "false": "true"}
# A statement that starts with one of these is a declaration or control flow,
# not a simple statement the delete operator may drop.
_NOT_SIMPLE = frozenset(
    """const let var function class type interface import export return if for
    while do switch case default break continue try catch finally else enum
    declare namespace async yield await""".split()
)
# After these a `+`/`-`/`!` is a prefix operator, not a binary one.
_OPERAND_END = ("ident", "number", "string", "template", "regex")
_KEYWORD_OPS = frozenset(
    """return typeof instanceof in of new delete void throw case do else yield
    await import export""".split()
)

# (start offset, end offset, replacement, operator, short description)
Edit = tuple[int, int, str, str, str]


def _is_operand_end(t: Token | None) -> bool:
    if t is None:
        return False
    if t.kind == "ident":
        return t.text not in _KEYWORD_OPS
    if t.kind == "punct":
        return t.text in (")", "]")
    return t.kind in _OPERAND_END


def _match(toks: list[Token], i: int, open_: str, close: str) -> int | None:
    """Index of the token closing the bracket opened at `toks[i]`."""
    depth = 0
    for k in range(i, len(toks)):
        if toks[k].text == open_:
            depth += 1
        elif toks[k].text == close:
            depth -= 1
            if depth == 0:
                return k
    return None


def _type_spans(toks: list[Token]) -> list[tuple[int, int]]:
    """Token index ranges [a, b] holding only types: `type X = ...;`,
    `interface X {...}`, `declare ...`, generic arguments `Name<...>` and
    `as`/`satisfies` casts up to the end of their type."""
    spans: list[tuple[int, int]] = []
    n = len(toks)
    for i, t in enumerate(toks):
        nxt = toks[i + 1] if i + 1 < n else None
        prev = toks[i - 1] if i else None
        if t.kind == "ident" and nxt is not None and nxt.kind == "ident":
            if t.text == "type" and (
                prev is None or prev.text in (";", "}", "{", "export", "declare")
            ):
                end = _statement_end(toks, i)
                spans.append((i, end))
            elif t.text == "interface":
                brace = next((k for k in range(i, n) if toks[k].text == "{"), None)
                end = _match(toks, brace, "{", "}") if brace is not None else None
                spans.append((i, end if end is not None else n - 1))
            elif t.text == "declare":
                spans.append((i, _statement_end(toks, i, block=True)))
        if (
            t.text in ("as", "satisfies")
            and t.kind == "ident"
            and _is_operand_end(prev)
        ):
            spans.append((i, _type_end(toks, i + 1)))
        if (
            t.text == "<"
            and prev is not None
            and prev.end == t.start
            and (prev.kind == "ident" or prev.text in (")", "]", ">"))
        ):
            spans.append((i, _generic_end(toks, i)))
    return spans


def _generic_end(toks: list[Token], i: int) -> int:
    """Index of the `>` closing the generic argument list opened at `toks[i]`;
    brackets inside it (object and function types) are skipped over."""
    angle = inner = 0
    for k in range(i, len(toks)):
        x = toks[k].text
        if x in ("(", "[", "{"):
            inner += 1
        elif x in (")", "]", "}"):
            inner -= 1
            if inner < 0:
                return k - 1
        elif inner == 0:
            if x == "<":
                angle += 1
            elif x in (">", ">>", ">>>"):
                angle -= len(x)
            elif x == ";":
                return k - 1
        if angle <= 0:
            return k
    return len(toks) - 1


def _statement_end(toks: list[Token], i: int, block: bool = False) -> int:
    """Index of the `;` ending the statement that starts at `toks[i]`, or of
    its last token when a closing bracket comes first. With `block`, a
    `{...}` that closes at depth 0 ends it too (`declare module "x" {...}`)."""
    depth = 0
    for k in range(i, len(toks)):
        x = toks[k].text
        if x in "([{":
            depth += 1
        elif x in ")]}":
            depth -= 1
            if depth < 0:
                return k - 1
            if block and depth == 0 and x == "}":
                return k
        elif x == ";" and depth == 0:
            return k
    return len(toks) - 1


def _type_end(toks: list[Token], i: int) -> int:
    """Last token of the type that starts at `toks[i]` (after `as`)."""
    depth = 0
    for k in range(i, len(toks)):
        x = toks[k].text
        if x in "([{<":
            depth += 1
        elif x in ")]}>":
            if depth == 0:
                return k - 1
            depth -= 1
        elif x in (";", ",", "=", "?", ":", "&&", "||", "??") and depth == 0:
            return k - 1
    return len(toks) - 1


def _spaced(src: str, t: Token) -> bool:
    """A binary operator as biome formats it: whitespace on both sides."""
    return (
        t.start > 0
        and src[t.start - 1] in " \t\n"
        and t.end < len(src)
        and src[t.end] in " \t\n"
    )


class _Lines:
    """1-based line of an offset, by bisection over the line starts."""

    def __init__(self, src: str) -> None:
        self.starts = [0] + [i + 1 for i, c in enumerate(src) if c == "\n"]

    def __call__(self, offset: int) -> int:
        return bisect.bisect_right(self.starts, offset)


def _line_of(src: str, offset: int) -> int:
    return src.count("\n", 0, offset) + 1


def _line_text(src: str, line: int) -> str:
    return src.splitlines()[line - 1].strip() if line <= len(src.splitlines()) else ""


def edits(src: str, lines: set[int]) -> list[Edit]:
    """Every mutation of a token that starts on one of `lines` (1-based)."""
    toks = code_tokens(src)
    line_of = _Lines(src)
    skip: set[int] = set()
    for a, b in _type_spans(toks):
        skip.update(range(a, b + 1))
    out: list[Edit] = []

    def add(a: int, b: int, new: str, op: str, desc: str) -> None:
        out.append((a, b, new, op, desc))

    for i, t in enumerate(toks):
        if i in skip or line_of(t.start) not in lines:
            continue
        prev = toks[i - 1] if i else None
        x = t.text
        if (
            t.kind == "punct"
            and x in _COMPARE
            and (x not in ("<", ">") or _spaced(src, t))
        ):
            add(
                t.start, t.end, _COMPARE[x], "flip-compare", f"`{x}` -> `{_COMPARE[x]}`"
            )
        elif (
            t.kind == "punct"
            and x in _ARITH
            and _spaced(src, t)
            and _is_operand_end(prev)
            and (i + 1 == len(toks) or toks[i + 1].text not in ("as", "from"))
        ):  # `import type * as m` and `export * from` are not products
            add(t.start, t.end, _ARITH[x], "arith", f"`{x}` -> `{_ARITH[x]}`")
        elif t.kind == "punct" and x in _LOGIC:
            add(t.start, t.end, _LOGIC[x], "and-or", f"`{x}` -> `{_LOGIC[x]}`")
        elif t.kind == "punct" and x == "!" and not _is_operand_end(prev):
            add(t.start, t.end, "", "drop-not", "`!` removed")
        elif t.kind == "ident" and x in _BOOL and (prev is None or prev.text != "."):
            add(t.start, t.end, _BOOL[x], "flip-bool", f"`{x}` -> `{_BOOL[x]}`")
        elif t.kind == "number" and x.isdigit():
            n = int(x)
            add(t.start, t.end, str(n + 1), "const+1", f"`{n}` -> `{n + 1}`")
            if n > 0:
                add(t.start, t.end, str(n - 1), "const-1", f"`{n}` -> `{n - 1}`")
        elif (
            t.kind == "ident"
            and x == "if"
            and i + 1 < len(toks)
            and toks[i + 1].text == "("
        ):
            close = _match(toks, i + 1, "(", ")")
            if close is not None and close > i + 2:
                a, b = toks[i + 2].start, toks[close - 1].end
                cond = src[a:b]
                add(a, b, f"!({cond})", "negate-if", f"`{_short(cond)}` -> `!(...)`")
        elif t.kind == "ident" and x == "return" and (prev is None or prev.text != "."):
            end = _statement_end(toks, i + 1) if i + 1 < len(toks) else i
            body = toks[i + 1 : end + 1]
            if body and body[-1].text == ";":
                body = body[:-1]
            value = src[body[0].start : body[-1].end] if body else ""
            if (
                body
                and value not in ("undefined", "void 0")
                and toks[i + 1].text not in (";", "}")
            ):
                add(
                    body[0].start,
                    body[-1].end,
                    "undefined",
                    "return-undefined",
                    f"`return {_short(value)}` -> `return undefined`",
                )
        if (
            _starts_line(src, t)
            and t.kind in ("ident", "punct")
            and x not in _NOT_SIMPLE
            and (prev is None or prev.text in (";", "{", "}"))
        ):  # a statement of its own, not the rest of the line above
            end = _statement_end(toks, i)
            if (
                toks[end].text == ";"
                and line_of(toks[end].start) == line_of(t.start)
                and (t.kind == "ident" or x in ("(", "["))
                and not _colon_at_top(toks, i, end)
            ):
                stmt = src[t.start : toks[end].end]
                add(
                    t.start,
                    toks[end].end,
                    ";",
                    "delete-statement",
                    f"delete `{_short(stmt)}`",
                )
    return out


def _colon_at_top(toks: list[Token], a: int, b: int) -> bool:
    """A `:` outside brackets: a type member, an object property or a
    ternary, never a plain expression statement that may become `;`."""
    depth = 0
    for k in range(a, b + 1):
        x = toks[k].text
        if x in "([{":
            depth += 1
        elif x in ")]}":
            depth -= 1
        elif x == ":" and depth == 0:
            return True
    return False


def _starts_line(src: str, t: Token) -> bool:
    line_start = src.rfind("\n", 0, t.start) + 1
    return not src[line_start : t.start].strip()


def _short(text: str, n: int = 60) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 3] + "..."


def _is_source(path: str, source_dirs: list[str]) -> bool:
    from fnmatch import fnmatch

    if not path.endswith(".ts") or path.endswith(".d.ts"):
        return False
    if not any(path.startswith(d.rstrip("/") + "/") for d in source_dirs):
        return False
    # TEST_GLOBS are git globs; `**/` also matches no directory at all.
    return not any(
        fnmatch(path, g) or fnmatch(path, g.replace("/**/", "/")) for g in TEST_GLOBS
    )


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
        if _is_source(path, source_dirs):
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

    candidates: list[tuple[str, int, int, str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for path in sorted(added):
        text = whole[path]
        for a, b, new, op, desc in sorted(
            edits(text, added[path]), key=lambda e: (e[0], e[3], e[4])
        ):
            mutated = text[:a] + new + text[b:]
            if mutated == text or (path, mutated) in seen:
                continue
            seen.add((path, mutated))
            line = _line_of(text, a)
            candidates.append(
                (
                    path,
                    line,
                    a,
                    op,
                    f"line {line} ({op}): {desc} in `{_short(_line_text(text, line), 80)}`",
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
