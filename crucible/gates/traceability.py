"""G10 traceability: requirements <-> tests <-> the instruction."""

from __future__ import annotations

import ast
import re
import time

from crucible.gates._scoring import defined_names, source_files
from crucible.models import Candidate, GateResult
from crucible.workspace import Workspace

_TAG = re.compile(r"^test_r(\d+)_")


def _test_names(source: str) -> list[str]:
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


def run(cand: Candidate, ws: Workspace, adapter=None) -> GateResult:
    """`adapter` supplies the package name and the names that already exist in the
    baseline; without it the adapter is looked up from the candidate id."""
    start = time.monotonic()
    if adapter is None:
        from crucible.adapters import get_adapter

        adapter = get_adapter(cand.id.split("-", 1)[0])
    package = adapter.package_import
    instruction = ws.instruction.read_text() if ws.instruction.exists() else ""
    req_ids = {r.id.upper() for r in cand.requirements}
    tests = {t for body in ws.feature_tests().values() for t in _test_names(body)}

    tagged: dict[str, list[str]] = {r: [] for r in req_ids}
    untagged, unknown = [], []
    for t in sorted(tests):
        m = _TAG.match(t)
        if not m:
            untagged.append(t)
        elif f"R{m.group(1)}" in tagged:
            tagged[f"R{m.group(1)}"].append(t)
        else:
            unknown.append(t)
    uncovered = sorted(r for r, ts in tagged.items() if not ts)

    modules = {f.rsplit("/", 1)[-1].removesuffix(".py") for f in source_files(adapter)}
    used: set[str] = set()
    for body in ws.feature_tests().values():
        used |= package_names(body, package, modules)
    # A name the solver can find in the baseline needs no mention; a new one does.
    existing = defined_names(adapter, adapter.base_commit)
    unmentioned = sorted(
        n
        for n in used
        if n not in existing and not re.search(rf"\b{re.escape(n)}\b", instruction)
    )

    details = ws.write_gate_details(
        "traceability",
        {
            "tests_per_requirement": tagged,
            "uncovered_requirements": uncovered,
            "untagged_tests": untagged,
            "unknown_requirement_tests": unknown,
            "names_used": sorted(used),
            "names_not_in_instruction": unmentioned,
        },
    )
    return GateResult(
        gate="G10 traceability",
        group="specified",
        priority="must",
        passed=not (uncovered or untagged or unknown or unmentioned),
        metrics={
            "requirements": len(req_ids),
            "tests": len(tests),
            "uncovered": len(uncovered),
            "untagged": len(untagged) + len(unknown),
            "unmentioned_names": len(unmentioned),
        },
        details_path=details,
        seconds=round(time.monotonic() - start, 2),
    )
