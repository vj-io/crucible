"""G16 variation: how different the shipped tasks are from each other, and the
five planner constraints of docs/TASK_TAXONOMY.md. Writes
evidence/set/variation.json, for example:

    {"slot_coverage": {"subsystems": ["param-types", "help-formatting"], ...},
     "pairs": [{"a": "t-a", "b": "t-b", "files": 0.0, "symbols": 0.0, "instruction": 0.12}],
     "max": {"files": 0.5, "symbols": 0.0, "instruction": 0.12},
     "constraints": {"distinct_subsystems": {"passed": true, "detail": "..."}, ...}}
"""

from __future__ import annotations

import itertools
import json
import re
import time

from crucible.config import Config, Dirs
from crucible.gates._scoring import parse_patch
from crucible.models import Candidate, GateResult
from crucible.workspace import Workspace

_STOP = frozenset(
    """a an and are as at be been but by can could do does for from had has have if in into is it its
    must no not of on or should so such than that the their then there these this those to was were
    will with without would you your any all each every only also when where which who whom whose
    use used using one two may might shall""".split()
)
_SYMBOL = re.compile(
    r"^(?:async\s+def|def|class)\s+(\w+)|^([A-Za-z_]\w*)\s*(?::[^=]*)?=(?!=)"
)


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def changed_files(patch: str) -> set[str]:
    return {f.path for f in parse_patch(patch)}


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


def tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z0-9_]+", text.lower()) if w not in _STOP}


def run(
    cands: list[Candidate],
    workspaces: list[Workspace],
    cfg: Config,
    dirs: Dirs | None = None,
) -> GateResult:
    start = time.monotonic()
    dirs = dirs or Dirs()
    files = [changed_files(ws.solution.read_text()) for ws in workspaces]
    symbols = [changed_symbols(ws.solution.read_text()) for ws in workspaces]
    words = [tokens(ws.instruction.read_text()) for ws in workspaces]
    pairs = [
        {
            "a": cands[i].id,
            "b": cands[j].id,
            "files": round(jaccard(files[i], files[j]), 4),
            "symbols": round(jaccard(symbols[i], symbols[j]), 4),
            "shared_symbols": sorted(symbols[i] & symbols[j]),
            "instruction": round(jaccard(words[i], words[j]), 4),
        }
        for i, j in itertools.combinations(range(len(cands)), 2)
    ]
    peak = {
        k: max((p[k] for p in pairs), default=0.0)
        for k in ("files", "symbols", "instruction")
    }

    pl = cfg.planner
    per_subsystem: dict[str, int] = {}
    for c in cands:
        per_subsystem[c.slot.subsystem] = per_subsystem.get(c.slot.subsystem, 0) + 1
    kinds = {c.change_kind or c.slot.change_kind for c in cands}
    interacting = sum(c.slot.depth in ("paired", "cross-cutting") for c in cands)
    counts = [len(c.requirements) for c in cands]
    constraints = {
        "distinct_subsystems": (
            max(per_subsystem.values(), default=0) <= pl.max_tasks_per_subsystem,
            f"tasks per subsystem: {per_subsystem}",
        ),
        "all_change_kinds": (
            len(kinds) == 3 or not pl.require_all_change_kinds,
            f"kinds present: {sorted(kinds)}",
        ),
        "interacting_tasks": (
            interacting >= pl.min_interacting_tasks,
            f"{interacting} paired or cross-cutting, need {pl.min_interacting_tasks}",
        ),
        "no_shared_symbol": (
            not any(p["shared_symbols"] for p in pairs),
            f"shared: {sorted({s for p in pairs for s in p['shared_symbols']})}",
        ),
        "requirement_counts": (
            any(4 <= n <= 6 for n in counts) and any(n >= 10 for n in counts),
            f"requirement counts: {counts}",
        ),
    }
    result = {
        "slot_coverage": {
            "subsystems": sorted(per_subsystem),
            "change_kinds": sorted(kinds),
            "depths": sorted({c.slot.depth for c in cands}),
        },
        "pairs": pairs,
        "max": peak,
        "constraints": {
            k: {"passed": ok, "detail": d} for k, (ok, d) in constraints.items()
        },
    }
    out = dirs.evidence / "set" / "variation.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1) + "\n")
    return GateResult(
        gate="G16 variation",
        group="distinct",
        priority="must",
        passed=all(ok for ok, _ in constraints.values()),
        metrics={
            "tasks": len(cands),
            "subsystems": len(per_subsystem),
            "change_kinds": len(kinds),
            "depths": len(result["slot_coverage"]["depths"]),
            "max_file_jaccard": peak["files"],
            "max_symbol_jaccard": peak["symbols"],
            "max_instruction_jaccard": peak["instruction"],
            **{f"constraint_{k}": ok for k, (ok, _) in constraints.items()},
        },
        details_path=str(out),
        seconds=round(time.monotonic() - start, 2),
    )
