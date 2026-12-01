"""G5 second solution: an independent solver, who saw only the instruction,
must produce a patch that scores 1.0 and is not the reference."""

from __future__ import annotations

import time

from crucible.gates._scoring import row_dict, score_patches
from crucible.models import Candidate, GateResult
from crucible.workspace import Workspace


def _normalise(patch: str) -> str:
    # `index` lines and whitespace say nothing about the code.
    return "".join(
        "".join(ln.split()) for ln in patch.splitlines() if not ln.startswith("index ")
    )


def run(adapter, ws: Workspace, cand: Candidate) -> GateResult:
    start = time.monotonic()
    reference = _normalise(ws.solution.read_text())
    rows = score_patches(adapter, ws, "solver")
    out = []
    for row in rows:
        d = row_dict(row)
        d["differs"] = (
            _normalise((ws.attacks("solver") / f"{row.name}.patch").read_text())
            != reference
        )
        out.append(d)
    independent = [d for d in out if d["reward"] == 1.0 and d["differs"]]
    details = ws.write_gate_details("second_solution", {"patches": out})
    return GateResult(
        gate="G5 second solution",
        group="solvable",
        priority="should",
        passed=bool(independent),
        metrics={
            "patches": len(out),
            "independent": len(independent),
            "best_reward": max((d["reward"] or 0.0 for d in out), default=0.0),
        },
        details_path=details,
        seconds=round(time.monotonic() - start, 2),
    )
