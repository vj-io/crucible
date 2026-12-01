"""G17 lint and G18 matrix: verdicts on what stages/harbor.py measured on a
packaged task. Pure functions over the parsed records."""

from __future__ import annotations

from crucible.models import GateResult


def lint_gate(lint: dict, details_path: str | None = None) -> GateResult:
    """`lint` is {"default": {"exit", "findings"}, "all": {...}}. Passes only
    when both rule sets report nothing and exit 0."""
    default, every = lint.get("default", {}), lint.get("all", {})
    clean = [r.get("exit") == 0 and r.get("findings") == [] for r in (default, every)]
    return GateResult(
        gate="G17 lint",
        group="harbor",
        priority="must",
        passed=all(clean),
        metrics={
            "findings_default": len(default.get("findings") or []),
            "findings_all": len(every.get("findings") or []),
            "exit_default": default.get("exit"),
            "exit_all": every.get("exit"),
        },
        details_path=details_path,
    )


def matrix_gate(
    nop: list[dict], oracle: list[dict], runs: int, details_path: str | None = None
) -> GateResult:
    """Each record has "reward" and "regression_ok" (from grade.json). nop
    must be 0.0 with the regression suite green (0.0 from a regression is
    not a pass), oracle 1.0, `runs` of each, no null rewards."""
    rewards = [r.get("reward") for r in nop + oracle]
    ok = (
        len(nop) == runs
        and len(oracle) == runs
        and all(r.get("reward") == 0.0 and r.get("regression_ok") is True for r in nop)
        and all(r.get("reward") == 1.0 for r in oracle)
    )
    return GateResult(
        gate="G18 matrix",
        group="harbor",
        priority="must",
        passed=ok,
        metrics={
            "runs": runs,
            "nop_runs": len(nop),
            "oracle_runs": len(oracle),
            "nop_at_0_green": sum(
                r.get("reward") == 0.0 and r.get("regression_ok") is True for r in nop
            ),
            "oracle_at_1": sum(r.get("reward") == 1.0 for r in oracle),
            "null_rewards": sum(x is None for x in rewards),
        },
        details_path=details_path,
    )
