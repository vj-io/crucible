"""G6 ablation: removing one requirement's behaviour must be noticed by a test
tagged with that requirement."""

from __future__ import annotations

import time

from crucible.gates._scoring import caught_by_tag, row_dict, score_patches
from crucible.models import Candidate, GateResult
from crucible.workspace import Workspace


def run(adapter, ws: Workspace, cand: Candidate) -> GateResult:
    start = time.monotonic()
    rows = score_patches(adapter, ws, "ablation")
    ok: dict[str, list[str]] = {}
    survivors = []
    for row in rows:
        r, tag = row.result, row.meta.get("violates")
        caught = (
            r.applied
            and r.reward is not None
            and r.reward < 1.0
            and caught_by_tag(adapter, r, tag)
        )
        if caught:
            ok.setdefault(tag.upper(), []).append(row.name)
        else:
            survivors.append(
                {
                    "name": row.name,
                    "violates": tag,
                    "reward": r.reward,
                    "description": row.meta.get("description", "") or r.reason,
                }
            )
    missing = [q.id for q in cand.requirements if q.id.upper() not in ok]
    # A requirement with a good ablation patch passes even if a second, bad one exists
    # for it; a requirement with none is a survivor in its own right.
    survivors += [
        {
            "name": f"missing:{q}",
            "violates": q,
            "reward": None,
            "description": "no ablation patch that applies, scores below 1.0 and fails a test tagged with this requirement",
        }
        for q in missing
        if not any(s["violates"] == q for s in survivors)
    ]
    details = ws.write_gate_details(
        "ablation",
        {
            "patches": [row_dict(r) for r in rows],
            "survivors": survivors,
            "uncovered": missing,
        },
    )
    return GateResult(
        gate="G6 ablation",
        group="strict",
        priority="must",
        passed=bool(cand.requirements) and not missing,
        metrics={
            "requirements": len(cand.requirements),
            "covered": len(cand.requirements) - len(missing),
            "patches": len(rows),
            "survivors": len(survivors),
        },
        details_path=details,
        seconds=round(time.monotonic() - start, 2),
    )
