"""experiments/model_swap/roles.py: the committed estimate is current, and its
one measured swap reproduces evidence/model_swap.json's figure."""

from __future__ import annotations

import json
import os
import subprocess
import sys

from crucible.config import ROOT


def test_role_swap_estimate_is_current() -> None:
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    script = ROOT / "experiments" / "model_swap" / "roles.py"
    run = subprocess.run(
        [sys.executable, str(script), "--check"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, run.stdout + run.stderr

    est = json.loads((ROOT / "evidence" / "role_swap_estimate.json").read_text())
    swap = json.loads((ROOT / "evidence" / "model_swap.json").read_text())
    first = est["scenarios"][0]
    assert first["swaps"] == {"repair": "claude-sonnet-5-5"}
    assert first["usd_per_shipped_task"] == swap["estimate"]["usd_per_shipped_task"]
    # Only swaps the model-swap rule accepted may be called measured passes.
    passes = {
        (role, model)
        for role, r in est["roles"].items()
        for model, o in r["options"].items()
        if o["quality"].startswith("measured: passes")
    }
    assert passes == {("repair", "claude-sonnet-5-5")}
