"""G15 cross-task: no task's reference solution may pass another task's
fail-to-pass tests. Writes the full matrix to evidence/set/cross_task.json.

The file looks like (two tasks, no overlap):

    {"tasks": ["t-a", "t-b"],
     "matrix": {"t-a": {"t-b": {"f2p_passed": 0, "f2p_total": 3, "reward": 0.0}},
                "t-b": {"t-a": {"f2p_passed": 0, "f2p_total": 25, "reward": 0.0}}},
     "violations": [], "errors": []}

`matrix[i][j]` is task j's tests run with task i's solution applied.
"""

from __future__ import annotations

import json
import time

from crucible.config import Dirs
from crucible.gates._scoring import WORKERS
from crucible.models import GateResult
from crucible.sandbox import Scenario, run_many
from crucible.workspace import Workspace


def run(
    adapter,
    workspaces: list[Workspace],
    dirs: Dirs | None = None,
    workers: int = WORKERS,
) -> GateResult:
    start = time.monotonic()
    dirs = dirs or Dirs()
    ids = [ws.load().id for ws in workspaces]
    matrix: dict[str, dict[str, dict]] = {i: {} for i in ids}
    violations, errors = [], []
    for j, wj in enumerate(workspaces):
        solvers = [i for i in range(len(workspaces)) if i != j]
        scenarios = [
            Scenario(
                f"cross:{ids[i]}->{ids[j]}",
                workspaces[i].solution.read_text(),
                patch_name=f"{ids[i]}.patch",
            )
            for i in solvers
        ]
        for i, r in zip(
            solvers,
            run_many(adapter, wj.tests, scenarios, workers=workers)
            if scenarios
            else [],
            strict=True,
        ):
            matrix[ids[i]][ids[j]] = {
                "f2p_passed": r.f2p_passed,
                "f2p_total": r.f2p_total,
                "reward": r.reward,
            }
            if (
                r.f2p_passed is None
            ):  # no grade: the pair is unproven, which is not a pass
                errors.append({"solution": ids[i], "tests": ids[j], "reason": r.reason})
            elif r.f2p_passed > 0:
                violations.append(
                    {"solution": ids[i], "tests": ids[j], "f2p_passed": r.f2p_passed}
                )
    out = dirs.evidence / "set" / "cross_task.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "tasks": ids,
                "matrix": matrix,
                "violations": violations,
                "errors": errors,
            },
            indent=1,
        )
        + "\n"
    )
    return GateResult(
        gate="G15 cross-task",
        group="distinct",
        priority="must",
        passed=len(ids) > 1 and not violations and not errors,
        metrics={
            "tasks": len(ids),
            "pairs": len(ids) * (len(ids) - 1),
            "violations": len(violations),
            "errors": len(errors),
        },
        details_path=str(out),
        seconds=round(time.monotonic() - start, 2),
    )
