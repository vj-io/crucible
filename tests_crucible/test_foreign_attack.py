"""experiments/foreign_attack: the evidence file is what the committed scores
and review give, and its totals add up."""

from __future__ import annotations

import json
import os
import subprocess
import sys

from crucible.config import ROOT


def test_foreign_attack_evidence_is_current() -> None:
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    script = ROOT / "experiments" / "foreign_attack" / "run.py"
    run = subprocess.run(
        [sys.executable, str(script), "check"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, run.stdout + run.stderr

    ev = json.loads((ROOT / "evidence" / "foreign_attack.json").read_text())
    lines = ev["lines"].values()
    both = ev["both"]["caught_by_shipped_tests"]
    assert both["of"] == sum(v["caught_by_shipped_tests"]["of"] for v in lines)
    assert both["caught"] == sum(v["caught_by_shipped_tests"]["caught"] for v in lines)
    for v in lines:
        rate = v["caught_by_shipped_tests"]
        # Every valid patch is either caught or a survivor the review judged.
        assert rate["caught"] + len(v["survivors"]) == rate["of"] == v["valid"]
        assert v["valid"] <= v["patches"]
    # RULE.md: more than one missed control voids the review.
    assert len(ev["review_controls"]["missed"]) <= 1
    assert ev["review_controls"]["asked"] == 2 * len(ev["tasks"])
