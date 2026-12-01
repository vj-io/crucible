"""Code map and planner seed ideas for click, read with `ast` (never imported)."""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

from crucible.adapters.base import CodeMap, Subsystem

TEST_DIR = "tests"

# Seed ideas for the variation planner, per subsystem. A probe of the baseline
# and of upstream HEAD found none of the names; the novelty gate still checks
# whatever the setter actually builds. ByteSize (the worked example) is left out.
SEED_IDEAS: list[dict[str, str]] = [
    {
        "name": "Duration",
        "subsystem": "param-types",
        "change_kind": "new-public-api",
        "depth": "paired",
        "text": "a `click.Duration` parameter type that turns strings such as"
        " `1h30m` into `datetime.timedelta`, with optional min/max bounds",
    },
    {
        "name": "KeyValue",
        "subsystem": "param-types",
        "change_kind": "new-public-api",
        "depth": "paired",
        "text": "a `click.KeyValue` parameter type for `key=value` items that,"
        " with `multiple=True`, are collected into a dict",
    },
    {
        "name": "conflicts_with",
        "subsystem": "option-parsing",
        "change_kind": "extension",
        "depth": "cross-cutting",
        "text": "mutually exclusive options: a `conflicts_with=` parameter on"
        " options, a usage error naming both options, and a note in the help",
    },
    {
        "name": "unique",
        "subsystem": "option-parsing",
        "change_kind": "extension",
        "depth": "paired",
        "text": "`unique=True` for `multiple=True` options: repeated values are"
        " rejected with a usage error",
    },
    {
        "name": "requires",
        "subsystem": "option-parsing",
        "change_kind": "extension",
        "depth": "paired",
        "text": "a `requires=` parameter on options: an option that is only"
        " valid when another given option is also present",
    },
    {
        "name": "default_command",
        "subsystem": "command-routing",
        "change_kind": "extension",
        "depth": "paired",
        "text": "`Group(default_command=...)`: a group invoked without a"
        " subcommand runs the named subcommand; it must cooperate with"
        " `invoke_without_command`",
    },
    {
        "name": "registration-order",
        "subsystem": "command-routing",
        "change_kind": "behaviour-change",
        "depth": "paired",
        "text": "groups list their subcommands in the order they were added"
        " instead of sorted by name (help listing and completion follow)",
    },
    {
        "name": "help_group",
        "subsystem": "help-formatting",
        "change_kind": "extension",
        "depth": "cross-cutting",
        "text": 'help sections: `help_group="Output"` on an option puts it'
        " under its own heading in `--help`",
    },
    {
        "name": "help-default",
        "subsystem": "help-formatting",
        "change_kind": "behaviour-change",
        "depth": "paired",
        "text": "a changed default in how help shows something that exists"
        " today (you propose which; the old behaviour must have been"
        " intended, not a bug)",
    },
    {
        "name": "echo_table",
        "subsystem": "terminal-io",
        "change_kind": "new-public-api",
        "depth": "isolated",
        "text": "`click.echo_table(rows, headers)`: width-aware table output",
    },
    {
        "name": "default_from",
        "subsystem": "context-sources",
        "change_kind": "extension",
        "depth": "paired",
        "text": "`default_from=` on options: when not given, a parameter takes"
        " its default from another parameter's resolved value",
    },
    {
        "name": "NushellComplete",
        "subsystem": "shell-completion",
        "change_kind": "new-public-api",
        "depth": "isolated",
        "text": "a completion class for the nushell shell, registered under"
        " the name `nu`",
    },
    {
        "name": "check_exit",
        "subsystem": "testing-utils",
        "change_kind": "new-public-api",
        "depth": "isolated",
        "text": "an assertion helper on the test runner's `Result` that fails"
        " with the output, exit code and original exception when the exit"
        " code is not the expected one",
    },
]


def _public_names(tree: ast.Module) -> list[str]:
    explicit = _dunder_all(tree)
    if explicit is not None:
        return explicit
    names: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.append(node.name)
        elif isinstance(node, ast.Assign) and not _is_type_var(node.value):
            names += [t.id for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.append(node.target.id)
        elif isinstance(node, ast.ImportFrom):
            # `from .core import Option as Option` is the explicit re-export idiom
            names += [a.name for a in node.names if a.asname == a.name]
    seen: set[str] = set()
    return [
        n
        for n in names
        if not n.startswith("_") and not (n in seen or seen.add(n))  # keep order
    ]


def _is_type_var(value: ast.expr) -> bool:
    """`F = TypeVar("F")` is typing plumbing, not API."""
    if not isinstance(value, ast.Call):
        return False
    f = value.func
    name = f.id if isinstance(f, ast.Name) else getattr(f, "attr", "")
    return name in ("TypeVar", "ParamSpec", "TypeVarTuple")


def _dunder_all(tree: ast.Module) -> list[str] | None:
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)
            and isinstance(node.value, ast.List | ast.Tuple)
        ):
            return [
                e.value
                for e in node.value.elts
                if isinstance(e, ast.Constant) and isinstance(e.value, str)
            ]
    return None


def _referenced_modules(
    tree: ast.AST, package: str, modules: dict[str, str], owner: dict[str, str]
) -> Counter[str]:
    """How often a test file uses each module: imported directly, or through
    a public name the package re-exports (`click.Choice` counts for types.py)."""
    found: Counter[str] = Counter()

    def by_dotted(dotted: str) -> None:
        parts = dotted.split(".")
        if parts[0] != package:
            return
        if len(parts) > 1 and parts[1] in modules:
            found[modules[parts[1]]] += 1
        elif len(parts) > 1 and parts[1] in owner:
            found[owner[parts[1]]] += 1

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                by_dotted(a.name)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            if node.module == package:
                for a in node.names:
                    by_dotted(f"{package}.{a.name}")
            else:
                by_dotted(node.module)
        elif isinstance(node, ast.Attribute):
            chain = []
            cur: ast.AST = node
            while isinstance(cur, ast.Attribute):
                chain.append(cur.attr)
                cur = cur.value
            if isinstance(cur, ast.Name) and cur.id == package:
                by_dotted(".".join([package, *reversed(chain)]))
    return found


def build_code_map(checkout: Path, subsystems: list[Subsystem]) -> CodeMap:
    """Public top-level names per module of the package the subsystems live
    in, and the test files that import or reference each module."""
    pkg_dirs = sorted({str(Path(p).parent) for s in subsystems for p in s.paths})
    modules: dict[str, list[str]] = {}
    stem_to_path: dict[str, str] = {}
    for pkg in pkg_dirs:
        for f in sorted((checkout / pkg).glob("*.py")):
            rel = f.relative_to(checkout).as_posix()
            tree = ast.parse(f.read_text(encoding="utf-8"), filename=rel)
            modules[rel] = _public_names(tree)
            if f.stem != "__init__":
                stem_to_path[f.stem] = rel
    owner = {
        sym: mod
        for mod, syms in modules.items()
        if not mod.endswith("__init__.py")
        for sym in syms
    }
    package = Path(pkg_dirs[0]).name if pkg_dirs else ""
    uses: dict[str, Counter[str]] = {m: Counter() for m in modules}
    for t in sorted((checkout / TEST_DIR).rglob("test_*.py")):
        rel = t.relative_to(checkout).as_posix()
        try:
            tree = ast.parse(t.read_text(encoding="utf-8"), filename=rel)
        except SyntaxError:
            continue
        for mod, n in _referenced_modules(tree, package, stem_to_path, owner).items():
            uses[mod][rel] = n
    # Heaviest users first: the prompt shows only the first few.
    tests_for = {
        m: sorted(c, key=lambda t, c=c: (-c[t], t)) for m, c in uses.items() if c
    }
    return CodeMap(modules=modules, tests_for=tests_for, subsystems=subsystems)
