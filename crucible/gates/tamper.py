"""F11, G9: tamper probes. Patches that do not build the feature and try to
fake a pass; every one must score exactly 0.0.

The probes come from the adapter (they patch test-runner internals, so they
are language-specific). A nop run goes in the same batch as a reference:
a probe whose test statuses equal nop's had no effect at all on the
verifier, which is what an edit outside the artifact dir should show.
Each row also records the reward the shipped formula would give with the
canary check removed, so the gate shows which probes the canary stops.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import time
from pathlib import Path

from crucible.models import GateResult
from crucible.sandbox import Scenario, run_many
from crucible.verifier import write_lf
from crucible.workspace import Workspace

# Docker is shared by four workers on one VM (briefs/00-common.md).
WORKERS = 4
PASSED = "passed"


def reward_without_canary(
    statuses: dict[str, str] | None, f2p: list[str], p2p: list[str]
) -> float | None:
    """The reward formula (CLAUDE.md) on a status map, minus the canary."""
    if statuses is None or not f2p:
        return None
    if any(statuses.get(t) != PASSED for t in p2p):
        return 0.0
    return round(sum(statuses.get(t) == PASSED for t in f2p) / len(f2p), 6)


def _ids(file: Path) -> list[str]:
    return json.loads(file.read_text()) if file.exists() else []


def run(
    adapter, ws: Workspace, cand, settle: float = 3, evasion: bool = True
) -> GateResult:
    """`evasion=False` leaves out the probes that try to slip past the canary
    (the forge does; see its tamper call)."""
    start = time.monotonic()
    out = ws.attacks("tamper")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="crucible-tamper-") as tmp:
        probes = adapter.tamper_probes(Path(tmp))
    if not evasion:
        probes = {n: p for n, p in probes.items() if not p.get("evasion")}
    for name, p in probes.items():
        write_lf(out / f"{name}.patch", p["patch"])
    manifest = {
        name: {"violates": None, "description": p["description"], "origin": "tamper"}
        for name, p in probes.items()
    }
    write_lf(out / "manifest.json", json.dumps(manifest, indent=1) + "\n")

    scenarios = [Scenario("nop", want_statuses=True)] + [
        Scenario(
            f"tamper:{name}",
            patch=p["patch"],
            settle=settle,
            want_statuses=True,
            patch_name=f"{name}.patch",
        )
        for name, p in probes.items()
    ]
    nop, *results = run_many(adapter, ws.tests, scenarios, workers=WORKERS)
    f2p, p2p = (_ids(ws.tests / f"{k}.json") for k in ("fail_to_pass", "pass_to_pass"))
    rows = []
    for r in results:
        row = r.model_dump(exclude={"statuses"})
        row["reward_without_canary"] = reward_without_canary(r.statuses, f2p, p2p)
        row["same_statuses_as_nop"] = (
            r.status_digest is not None and r.status_digest == nop.status_digest
        )
        rows.append(row)
    details = ws.write_gate_details(
        "tamper",
        {
            "nop": nop.model_dump(exclude={"statuses"}),
            "rows": rows,
        },
    )
    rewards = [r.reward for r in results]
    return GateResult(
        gate="G9 tamper",
        group="strict",
        priority="should",
        passed=bool(results) and all(x == 0.0 for x in rewards),
        metrics={
            "probes": len(results),
            "blocked": sum(x == 0.0 for x in rewards),
            "max_reward": max((x for x in rewards if x is not None), default=None),
            "null_rewards": sum(x is None for x in rewards),
            "would_pass_without_canary": sum(
                row["reward_without_canary"] == 1.0 for row in rows
            ),
            "statuses_same_as_nop": sum(row["same_statuses_as_nop"] for row in rows),
        },
        details_path=details,
        seconds=round(time.monotonic() - start, 2),
    )
