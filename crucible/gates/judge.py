"""G12 judge: apply the pass rules to the judge agent's JSON (prompts/judge.md)."""

from __future__ import annotations

import json
import time

from crucible.models import Candidate, GateResult
from crucible.workspace import Workspace


def _score(v: object) -> float | None:
    v = v.get("score") if isinstance(v, dict) else v
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _verdict(data: dict, key: str) -> object:
    v = data.get(key)
    return v.get("verdict") if isinstance(v, dict) else None


def _scores(data: object) -> list[float]:
    raw = data.get("scores") if isinstance(data, dict) else None
    return (
        [s for v in raw.values() if (s := _score(v)) is not None]
        if isinstance(raw, dict)
        else []
    )


def evaluate(data: object, min_score: float) -> list[str]:
    """Reasons the judge's verdict fails the gate; empty when it passes."""
    if not isinstance(data, dict):
        return ["judge output is not a JSON object"]
    why = []
    scores = data.get("scores")
    if not isinstance(scores, dict) or not scores:
        why.append("no rubric scores")
    else:
        for name, v in scores.items():
            s = _score(v)
            if s is None:
                why.append(f"rubric {name}: no numeric score")
            elif s < min_score:
                why.append(f"rubric {name}: {s:g} < {min_score:g}")
    novelty, bug_fix = _verdict(data, "novelty"), _verdict(data, "bug_fix")
    if novelty != "new":
        why.append(f"novelty verdict is {novelty!r}, not 'new'")
    if bug_fix in (None, "bug-fix"):  # a missing verdict is an unfinished review
        why.append(f"bug-fix verdict is {bug_fix!r}")
    gaps = [
        g
        for g in data.get("spec_gaps") or []
        if isinstance(g, dict) and g.get("verdict") == "spec-gap"
    ]
    if gaps:
        why.append(f"{len(gaps)} spec gap(s) remain")
    return why


def run(ws: Workspace, cand: Candidate, min_score: float) -> GateResult:
    start = time.monotonic()
    try:
        data = json.loads(ws.judge_file.read_text())
        reasons = evaluate(data, min_score)
    except FileNotFoundError:
        data, reasons = None, ["judge.json is missing"]
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        data, reasons = None, [f"judge.json is not valid JSON: {e}"]
    scores = _scores(data)
    details = ws.write_gate_details("judge", {"reasons": reasons, "judge": data})
    return GateResult(
        gate="G12 judge",
        group="specified",
        priority="should",
        passed=not reasons,
        metrics={
            "min_rubric_score": min(scores) if scores else None,
            "reasons": "; ".join(reasons) or None,
        },
        details_path=details,
        seconds=round(time.monotonic() - start, 2),
    )
