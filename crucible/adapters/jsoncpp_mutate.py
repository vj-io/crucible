"""Mutation operators for the C++ lines a patch adds, for jsoncpp.

Each mutant changes one fragment of one added line: a relational, arithmetic
or logical operator, a boolean or integer constant, a returned value, or a
whole statement. Operators are found in the line with comments and literals
blanked, and binary operators only with a space on each side (jsoncpp's
clang-format style), so template brackets, `->` and `<<` are never touched.
Without type information some edits do not compile (`std::string - x`); a
mutant that does not compile would be "killed" by the build, not by a test,
so every candidate is first compiled with `-fsyntax-only` in the verifier
image and only the ones that compile are kept.
"""

from __future__ import annotations

import io
import random
import re
import subprocess
import tarfile
from collections.abc import Callable
from pathlib import Path

from crucible.adapters.base import Mutant
from crucible.adapters.click_mutate import _baseline_texts, _udiff
from crucible.adapters.jsoncpp_lang import line_scopes, mask
from crucible.gates._scoring import added_lines, parse_patch
from crucible.sandbox import build_image

SUFFIXES = (".cpp", ".h", ".inl")

# (operator, regex on the masked line, replacement)
SWAPS = [
    ("flip-compare", r" < ", " <= "),
    ("flip-compare", r" <= ", " < "),
    ("flip-compare", r" > ", " >= "),
    ("flip-compare", r" >= ", " > "),
    ("flip-compare", r" == ", " != "),
    ("flip-compare", r" != ", " == "),
    ("arith", r" \+ ", " - "),
    ("arith", r" - ", " + "),
    ("arith", r" \* ", " / "),
    ("arith", r" / ", " * "),
    ("arith", r" % ", " * "),
    ("arith", r" \+= ", " -= "),
    ("arith", r" -= ", " += "),
    ("arith", r"\+\+", "--"),
    ("arith", r"--", "++"),
    ("and-or", r" && ", " || "),
    ("and-or", r" \|\| ", " && "),
    ("negate", r"!(?=[A-Za-z_(])", ""),
    ("bool-literal", r"\btrue\b", "false"),
    ("bool-literal", r"\bfalse\b", "true"),
]
INT = re.compile(r"(?<![\w.])(\d+)(?![\w.])")
BITFIELD = re.compile(r"^\s*[\w:<>]+\s+\w+\s*:\s*\d+\s*;")
RETURN = re.compile(r"^(\s*return\s+)(.+?)(\s*;\s*)$")
BOOLISH = re.compile(
    r" (==|!=|<|>|<=|>=|&&|\|\|) |^!|^(is|has|can|should)\w*\(|[.>](is|has)[A-Z]\w*\("
)
POINTERISH = re.compile(r"^&|[Pp]tr\b|^[a-z]\w*_?ptr$")
REMOVABLE = re.compile(
    r"^\s*(?:\+\+|--)?[A-Za-z_][\w.]*(?:\[[^\]]*\])?(?:(?:->|\.|::)[A-Za-z_]\w*(?:\[[^\]]*\])?)*"
    r"\s*(?:\(.*\)|(?:=|\+=|-=|\*=|/=|\|=|&=|\^=|<<=|>>=|%=)\s*.+|\+\+|--)\s*;\s*$"
)

# (file, line, operator, description, mutated file text)
Candidate = tuple[str, int, str, str, str]


def line_edits(line: str, code: str, in_function: bool) -> list[tuple[str, str, str]]:
    """(operator, mutated line, description) for one source line; `code` is
    the line with comments and literals blanked."""
    out: list[tuple[str, str, str]] = []

    def edit(op: str, a: int, b: int, new: str) -> None:
        mutated = line[:a] + new + line[b:]
        if mutated != line:
            out.append(
                (
                    op,
                    mutated,
                    f"`{line[a:b].strip() or line[a:b]}` -> `{new.strip() or new}`",
                )
            )

    for op, rx, new in SWAPS:
        for m in re.finditer(rx, code):
            edit(op, m.start(), m.end(), new)
    if not BITFIELD.search(code):  # a bit-field's width changes nothing observable
        for m in INT.finditer(code):
            edit("const+1", m.start(), m.end(), str(int(m.group(1)) + 1))
    if in_function and (m := RETURN.match(code)):
        expr = m.group(2).strip()
        a, b = m.start(2), m.end(2)
        if BOOLISH.search(expr):
            edit("return-value", a, b, f"!({line[a:b]})")
        elif POINTERISH.search(expr) and expr != "nullptr":
            edit("return-value", a, b, "nullptr")
    if in_function and REMOVABLE.match(code) and code.count("(") == code.count(")"):
        out.append(("remove-stmt", "", f"removed `{line.strip()}`"))
    return out


def candidates(patched: Path, patch: str, source_dirs: list[str]) -> list[Candidate]:
    """Every single-fragment mutant of the patch's added lines, in a fixed order."""
    added: dict[str, set[int]] = {}
    for path, no, _ in added_lines(patch):
        if path.endswith(SUFFIXES) and any(
            path.startswith(d.rstrip("/") + "/") for d in source_dirs
        ):
            added.setdefault(path, set()).add(no)
    out: list[Candidate] = []
    seen: set[tuple[str, str]] = set()
    for path in sorted(added):
        text = (patched / path).read_text()
        lines = text.split("\n")
        code = mask(text).split("\n")
        scopes = line_scopes(text)
        for no in sorted(added[path]):
            if no > len(lines) or not code[no - 1].strip():
                continue
            in_function = any(s.kind == "function" for s in scopes[no - 1])
            for op, new_line, desc in line_edits(
                lines[no - 1], code[no - 1], in_function
            ):
                new_lines = (
                    lines[: no - 1]
                    + ([new_line] if op != "remove-stmt" else [])
                    + lines[no:]
                )
                mutated = "\n".join(new_lines)
                if mutated == text or (path, mutated) in seen:
                    continue
                seen.add((path, mutated))
                out.append((path, no, op, f"line {no} ({op}): {desc}", mutated))
    return out


CHECK = r"""
set -u
mkdir -p /in && tar -x -C /in
check() {
  w="/w/$1"
  mkdir -p "$w" && cp -a /in/base/. "$w/" && cp -a "/in/mut/$1/." "$w/"
  for f in $(cat "/in/lists/$1"); do
    g++ -fsyntax-only -DJSON_DLL_BUILD -I"$w/include" -I"$w/src/lib_json" "$w/$f" \
      > /dev/null 2>&1 || { echo "$1 0"; return; }
  done
  echo "$1 1"
}
export -f check
ls /in/mut | xargs -P 4 -I{} bash -c 'check {}'
"""


def _tar(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, text in sorted(files.items()):
            data = text.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def compiles_in_image(adapter, patched: Path, batch: list[Candidate]) -> list[bool]:
    """Compile each candidate's library sources (`-fsyntax-only`, the image's
    g++) with the mutated file in place; one container for the batch."""
    files: dict[str, str] = {}
    for d in adapter.source_dirs:
        for p in sorted((patched / d).rglob("*")):
            if p.is_file():
                files[f"base/{p.relative_to(patched).as_posix()}"] = p.read_text(
                    errors="replace"
                )
    lib = sorted(f.removeprefix("base/") for f in files if f.endswith(".cpp"))
    for i, (path, _, _, _, mutated) in enumerate(batch):
        files[f"mut/{i:04d}/{path}"] = mutated
        files[f"lists/{i:04d}"] = path if path.endswith(".cpp") else " ".join(lib)
    r = subprocess.run(
        ["docker", "run", "--rm", "-i", "--network", "none", "--cpus", "4",
         build_image(adapter), "bash", "-c", CHECK],
        input=_tar(files), capture_output=True, timeout=1800,
    )  # fmt: skip
    ok = dict(line.split() for line in r.stdout.decode().splitlines() if line.strip())
    if len(ok) != len(batch):
        raise RuntimeError(
            f"compile check reported {len(ok)} of {len(batch)}: {r.stderr[-300:]!r}"
        )
    return [ok[f"{i:04d}"] == "1" for i in range(len(batch))]


def mutants_for_patch(
    adapter,
    patched: Path,
    patch: str,
    max_mutants: int,
    seed: int,
    compiles: Callable[[list[Candidate]], list[bool]] | None = None,
) -> list[Mutant]:
    """At most `max_mutants` compiling mutants, chosen in a seeded order;
    each patch is the whole reference with one mutation, against the baseline."""
    check = compiles or (lambda batch: compiles_in_image(adapter, patched, batch))
    pool = candidates(patched, patch, adapter.source_dirs)
    random.Random(seed).shuffle(pool)
    kept: list[Candidate] = []
    while pool and len(kept) < max_mutants:
        batch, pool = (
            pool[: 2 * (max_mutants - len(kept))],
            pool[2 * (max_mutants - len(kept)) :],
        )
        kept += [c for c, ok in zip(batch, check(batch), strict=True) if ok]
    kept = kept[:max_mutants]
    kept.sort(key=lambda c: (c[0], c[1], c[2], c[3]))

    touched = sorted({f.path for f in parse_patch(patch)})
    base = _baseline_texts(patched, patch, touched)
    whole = {p: (patched / p).read_text() for p in touched if (patched / p).exists()}
    ref = {
        p: _udiff(base[p] or "", whole[p], p, base[p] is None)
        for p in whole
        if base[p] != whole[p]
    }
    out = []
    for i, (path, line, op, desc, mutated) in enumerate(kept, 1):
        diffs = {
            **ref,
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
