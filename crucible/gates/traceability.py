"""G10 traceability: requirements <-> tests <-> the instruction."""

from __future__ import annotations

import re
import time

from crucible.models import Candidate, GateResult
from crucible.workspace import Workspace

_TAG = re.compile(r"^test_r(\d+)_")


def run(cand: Candidate, ws: Workspace, adapter=None) -> GateResult:
    """`adapter` reads the tests and supplies the names that already exist in
    the baseline; without it the adapter is looked up from the candidate id."""
    start = time.monotonic()
    if adapter is None:
        from crucible.adapters import get_adapter

        adapter = get_adapter(cand.id.split("-", 1)[0])
    instruction = ws.instruction.read_text() if ws.instruction.exists() else ""
    req_ids = {r.id.upper() for r in cand.requirements}
    tests = {
        t for body in ws.feature_tests().values() for t in adapter.test_names(body)
    }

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

    used: set[str] = set()
    for body in ws.feature_tests().values():
        used |= adapter.names_used(body)
    # A name the solver can find in the baseline needs no mention; a new one does.
    existing = adapter.defined_names(adapter.base_commit)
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
