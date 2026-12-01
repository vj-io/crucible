"""G7 mutation: mutants of the lines the reference adds must be killed by the
hidden feature tests, or by the full suite."""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path

from crucible.config import Config
from crucible.gates._scoring import WORKERS
from crucible.models import Candidate, GateResult
from crucible.sandbox import Scenario, run_many
from crucible.workspace import Workspace

QUICK_TIMEOUT = 120


def _killed(r) -> bool:
    return r.timed_out or (r.applied and r.reward is not None and r.reward < 1.0)


def run(
    adapter,
    ws: Workspace,
    cand: Candidate,
    cfg: Config,
    equivalent: set[str] | None = None,
    workers: int = WORKERS,
) -> GateResult:
    """`equivalent`: mutant ids the judge marked as unable to change behaviour;
    they leave the denominator."""
    start = time.monotonic()
    equivalent = equivalent or set()
    reference = ws.solution.read_text()
    with tempfile.TemporaryDirectory(prefix="crucible-mut-") as tmp:
        patched = adapter.checkout(Path(tmp) / "patched")
        # The tar-based checkout has no .git, so `git apply` works on the tree itself.
        applied = subprocess.run(
            ["git", "apply", "--whitespace=nowarn", "-"],
            cwd=patched,
            input=reference,
            text=True,
            capture_output=True,
        )
        if applied.returncode != 0:
            return _failed(
                ws, start, f"reference patch does not apply: {applied.stderr[:200]}"
            )
        mutants = list(
            adapter.mutate(patched, reference, cfg.gates.mutation.max_mutants, cfg.seed)
        )
    if not mutants:
        return _failed(ws, start, "no mutants generated from the reference patch")

    d = ws.attacks("mutants")
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob("*.patch"):
        old.unlink()
    for m in mutants:
        (d / f"{m.id}.patch").write_text(m.patch)
    (d / "manifest.json").write_text(
        json.dumps(
            {
                m.id: {
                    "violates": None,
                    "description": m.description,
                    "origin": "mutation",
                    "operator": m.operator,
                    "file": m.file,
                    "line": m.line,
                }
                for m in mutants
            },
            indent=1,
        )
        + "\n"
    )

    files = (
        [cand.feature_test_file]
        if cand.feature_test_file
        else sorted(ws.feature_tests())
    )
    quick = adapter.quick_test_command(files)
    scenarios = [
        Scenario(
            f"mutant:{m.id}",
            m.patch,
            quick_cmd=quick,
            timeout=QUICK_TIMEOUT,
            patch_name=f"{m.id}.patch",
        )
        for m in mutants
    ]
    results = run_many(adapter, ws.tests, scenarios, workers=workers)

    # Survivors of the quick pass get the full verifier: a mutant that passes every
    # feature test may still break the regression suite.
    unsure = [i for i, r in enumerate(results) if r.applied and not _killed(r)]
    if unsure:
        full = run_many(
            adapter,
            ws.tests,
            [
                Scenario(
                    f"mutant-full:{mutants[i].id}",
                    mutants[i].patch,
                    patch_name=f"{mutants[i].id}.patch",
                )
                for i in unsure
            ],
            workers=workers,
        )
        for i, r in zip(unsure, full, strict=True):
            results[i] = r

    rows, survivors = [], []
    killed = timeouts = invalid = 0
    for m, r in zip(mutants, results, strict=True):
        if not r.applied:
            invalid += 1  # a generator fault, not a test result: left out of the score
            state = "invalid"
        elif m.id in equivalent:
            state = "equivalent"
        elif _killed(r):
            killed += 1
            timeouts += r.timed_out
            state = "killed"
        else:
            state = "survived"
            survivors.append(
                {
                    "name": m.id,
                    "violates": None,
                    "reward": r.reward,
                    "description": m.description,
                    "file": m.file,
                    "line": m.line,
                }
            )
        rows.append(
            {
                "id": m.id,
                "operator": m.operator,
                "file": m.file,
                "line": m.line,
                "description": m.description,
                "state": state,
                "reward": r.reward,
                "timed_out": r.timed_out,
                "reason": r.reason,
            }
        )
    scored = len(mutants) - invalid - sum(1 for r in rows if r["state"] == "equivalent")
    score = killed / scored if scored else 0.0
    min_score = cfg.gates.mutation.min_score
    details = ws.write_gate_details(
        "mutation",
        {
            "score": score,
            "note": "a timeout counts as killed; a mutant that survives the quick pass is re-scored with the full verifier",
            "mutants": rows,
            "survivors": survivors,
        },
    )
    return GateResult(
        gate="G7 mutation",
        group="strict",
        priority="must",
        passed=scored > 0 and score >= min_score,
        metrics={
            "total": len(mutants),
            "killed": killed,
            "timeouts_counted_as_killed": timeouts,
            "equivalent": len(equivalent & {m.id for m in mutants}),
            "invalid": invalid,
            "survivors": len(survivors),
            "score": round(score, 4),
            "min_score": min_score,
        },
        details_path=details,
        seconds=round(time.monotonic() - start, 2),
    )


def _failed(ws: Workspace, start: float, reason: str) -> GateResult:
    details = ws.write_gate_details("mutation", {"error": reason, "survivors": []})
    return GateResult(
        gate="G7 mutation",
        group="strict",
        priority="must",
        passed=False,
        metrics={"reason": reason},
        details_path=details,
        seconds=round(time.monotonic() - start, 2),
    )
