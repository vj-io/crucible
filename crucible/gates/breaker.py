"""G8 breaker: wrong-but-plausible patches must each be caught by a test
tagged with the requirement they violate."""

from __future__ import annotations

import time

from crucible.gates._scoring import caught_by_tag, row_dict, score_patches
from crucible.models import Candidate, GateResult
from crucible.workspace import Workspace


def run(adapter, ws: Workspace, cand: Candidate, min_patches: int) -> GateResult:
    start = time.monotonic()
    rows = score_patches(adapter, ws, "breaker")
    valid, caught, survivors, invalid = [], [], [], []
    for row in rows:
        r = row.result
        if not (r.applied and r.reward is not None and r.p2p_failed_count == 0):
            invalid.append(row)  # does not apply, crashes, or breaks existing behaviour
            continue
        valid.append(row)
        tag = row.meta.get("violates")
        if r.reward < 1.0 and caught_by_tag(adapter, r, tag):
            caught.append(row)
        else:
            survivors.append(
                {
                    "name": row.name,
                    "violates": tag,
                    "reward": r.reward,
                    "description": row.meta.get("description", ""),
                }
            )
    highest = max((r.reward for r in valid), default=0.0)
    details = ws.write_gate_details(
        "breaker",
        {
            "patches": [row_dict(r) for r in rows],
            "invalid": [r.name for r in invalid],
            "survivors": survivors,
        },
    )
    return GateResult(
        gate="G8 breaker",
        group="strict",
        priority="should",
        passed=len(valid) >= min_patches and not survivors,
        metrics={
            "patches": len(rows),
            "valid": len(valid),
            "caught": len(caught),
            "survivors": len(survivors),
            "min_patches": min_patches,
            "highest_wrong_reward": highest,
        },
        details_path=details,
        seconds=round(time.monotonic() - start, 2),
    )
