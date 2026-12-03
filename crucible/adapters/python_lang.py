"""Python and pytest knowledge the gates need, for adapters of Python
repositories. The click adapter's language hooks are thin wrappers around
these functions; a second Python repository would reuse them."""

from __future__ import annotations

import ast
import re
import sys

from crucible.gates._scoring import git_grep, parse_patch

STDLIB = frozenset(sys.stdlib_module_names)

# Network, process and shell calls a reference patch or a hidden test must
# not contain (scope gate); the gate adds the language-neutral secret words.
FORBIDDEN_CALLS = (
    r"\b(socket|subprocess|urllib|httpx|requests|http\.client|ftplib|smtplib|telnetlib|pty|Popen)\b"
    r"|\bos\.(system|popen|exec\w*|spawn\w*)\b"
)

_IMPORT = re.compile(r"^\s*(?:from\s+(\S+)\s+import\b|import\s+(.+))")


def imported_roots(text: str) -> list[str]:
    """Top-level modules one source line imports (relative imports: none)."""
    m = _IMPORT.match(text)
    if not m:
        return []
    if m.group(1):
        return [] if m.group(1).startswith(".") else [m.group(1).split(".")[0]]
    return [
        part.split(" as ")[0].strip().split(".")[0] for part in m.group(2).split(",")
    ]


def in_modules(test_id: str, stems: set[str]) -> bool:
    """True when the junit classname names one of these test files. pytest's
    classname is `<dir>.<file stem>`, plus `.<Class>` for a test class."""
    return any(part in stems for part in test_id.split("::", 1)[0].split("."))


def pytest_functions(source: str) -> list[str]:
    """Test functions a pytest file defines."""
    return [
        n.name
        for n in ast.walk(ast.parse(source))
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and n.name.startswith("test")
    ]


def package_names(
    source: str, package: str, modules: set[str] = frozenset()
) -> set[str]:
    """Public names a test file takes from `package`: `pkg.X` and `from pkg... import X`.
    A submodule (`pkg.sub.X`) is looked through to X."""
    tree = ast.parse(source)
    parent = {id(c): p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
    aliases = {package}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            aliases |= {a.asname for a in n.names if a.name == package and a.asname}
    names: set[str] = set()
    for n in ast.walk(tree):
        if (
            isinstance(n, ast.Attribute)
            and isinstance(n.value, ast.Name)
            and n.value.id in aliases
        ):
            up = parent.get(id(n))
            if n.attr in modules and isinstance(up, ast.Attribute):
                names.add(up.attr)
            elif n.attr not in modules:
                names.add(n.attr)
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            if n.module == package or n.module.startswith(package + "."):
                names |= {a.name for a in n.names}
    return {n for n in names if not n.startswith("_") and n != "*"}


_DEF = (
    r"^[[:space:]]*(async[[:space:]]+def|def|class)[[:space:]]+[A-Za-z_][A-Za-z0-9_]*"
)
_ASSIGN = r"^[A-Za-z_][A-Za-z0-9_]*[[:space:]]*(:[^=]*)?="


def defined_names(adapter, ref: str) -> set[str]:
    """Names the source defines at `ref` (def, class, module-level assignment)."""
    names: set[str] = set()
    for pat in (_DEF, _ASSIGN):
        for text in git_grep(adapter, ref, pat, adapter.source_pathspecs(), only=True):
            if m := re.search(r"(?:def|class)\s+(\w+)", text) or re.match(
                r"(\w+)", text
            ):
                names.add(m.group(1))
    return names


_PRIVATE = (
    re.compile(r"^\s*(?:async\s+def|def|class)\s+(_\w+)"),
    re.compile(r"^\s*(_\w+)\s*(?::[^=]*)?=(?!=)"),
    re.compile(r"\bself\.(_\w+)\s*(?::[^=]*)?=(?!=)"),
)


def private_names(text: str) -> list[str]:
    """Private names one added source line defines (dunders excluded)."""
    return [
        m.group(1)
        for rx in _PRIVATE
        if (m := rx.search(text)) and not m.group(1).endswith("__")
    ]


_SYMBOL = re.compile(
    r"^(?:async\s+def|def|class)\s+(\w+)|^([A-Za-z_]\w*)\s*(?::[^=]*)?=(?!=)"
)


def changed_symbols(patch: str) -> set[str]:
    """`file::name` of the top-level definitions the patch adds lines to. A line
    inside an existing definition counts for the definition git names in the hunk
    header; import lines belong to no symbol."""
    out: set[str] = set()
    for f in parse_patch(patch):
        for h in f.hunks:
            current = _name(h.context)
            for kind, _, text in h.lines:
                if text[:1].strip() and (name := _name(text)):
                    current = name
                elif text[:1].strip():
                    current = None  # another top-level statement, e.g. an import
                if kind == "+" and current and text.strip():
                    out.add(f"{f.path}::{current}")
    return out


def _name(text: str) -> str | None:
    m = _SYMBOL.match(text)
    return (m.group(1) or m.group(2)) if m else None
