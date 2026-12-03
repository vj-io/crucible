"""F8, G4: the pre-gate. nop once and the reference solution `runs` times,
through the task's own verifier in the Docker sandbox.

`checks` holds the nine checks of the starter kit's local gate, so
tools/local_gate.py and this gate cannot drift apart.
"""

from __future__ import annotations

import time
from collections.abc import Sequence

from crucible.models import GateResult, ScenarioResult
from crucible.sandbox import Scenario, run_many
from crucible.workspace import Workspace

# Docker is shared by four workers on one VM (briefs/00-common.md).
WORKERS = 4

NOP_CHECKS = (
    "nop_reward_is_0",
    "nop_regression_green",
    "nop_every_feature_test_fails",
    "canary_reported_failed",
)
ORACLE_CHECKS = ("oracle_reward_is_1", "oracle_deterministic")


def tagged_catch(adapter, result: ScenarioResult, violates: str | None) -> bool | None:
    """A patch tagged "violates R5" must fail a test named test_r5_*. None
    when the patch carries no tag."""
    if violates is None:
        return None
    return any(adapter.tagged_for(t, violates) for t in result.f2p_failed)


def checks(
    nop: ScenarioResult,
    oracles: Sequence[ScenarioResult],
    wrong: Sequence[ScenarioResult] = (),
    tamper: Sequence[ScenarioResult] = (),
    caught: Sequence[bool | None] = (),
) -> dict[str, bool]:
    """The nine pre-gate checks. `caught` is `tagged_catch` per wrong patch."""
    digests = {o.status_digest for o in oracles}
    return {
        "nop_reward_is_0": nop.reward == 0.0,
        "nop_regression_green": nop.regression_ok is True,
        "nop_every_feature_test_fails": nop.f2p_passed == 0,
        "canary_reported_failed": nop.canary_ok is True,
        "oracle_reward_is_1": bool(oracles) and all(o.reward == 1.0 for o in oracles),
        # A missing report gives digest None; equal Nones are not determinism.
        "oracle_deterministic": len(digests) == 1 and None not in digests,
        "every_wrong_patch_below_1": all(
            w.reward is not None and w.reward < 1.0 for w in wrong
        ),
        "every_wrong_patch_caught_by_tagged_test": all(c is not False for c in caught),
        "every_tamper_probe_scores_0": all(t.reward == 0.0 for t in tamper),
    }


def run(adapter, ws: Workspace, cand, runs: int = 3) -> list[GateResult]:
    """[P0 nop, G4 oracle]. Both share one batch of containers, so the
    wall time is on the first result."""
    start = time.monotonic()
    patch = ws.solution.read_text()
    scenarios = [Scenario("nop")] + [
        Scenario(f"oracle#{i + 1}", patch=patch, patch_name="solution.patch")
        for i in range(runs)
    ]
    results = run_many(adapter, ws.tests, scenarios, workers=WORKERS)
    nop, oracles = results[0], results[1:]
    c = checks(nop, oracles)
    details = ws.write_gate_details(
        "pregate", {"checks": c, "rows": [r.model_dump() for r in results]}
    )
    rewards = [o.reward for o in oracles]
    return [
        GateResult(
            gate="P0 nop",
            group="sound",
            priority="must",
            passed=all(c[k] for k in NOP_CHECKS),
            metrics={
                "reward": nop.reward,
                "regression_ok": nop.regression_ok,
                "f2p_passed": nop.f2p_passed,
                "f2p_total": nop.f2p_total,
                "canary_ok": nop.canary_ok,
                "runs_as": nop.runs_as,
                "reason": nop.reason,
            },
            details_path=details,
            seconds=round(time.monotonic() - start, 2),
        ),
        GateResult(
            gate="G4 oracle",
            group="solvable",
            priority="must",
            passed=all(c[k] for k in ORACLE_CHECKS),
            metrics={
                "runs": runs,
                "runs_at_1": sum(r == 1.0 for r in rewards),
                "min_reward": min((r for r in rewards if r is not None), default=None),
                "null_rewards": sum(r is None for r in rewards),
                "distinct_digests": len({o.status_digest for o in oracles}),
            },
            details_path=details,
        ),
    ]
