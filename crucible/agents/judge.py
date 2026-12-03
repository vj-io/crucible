"""Judge agent: rubric scores and verdicts on novelty, bug fix, spec gaps and
surviving mutants. No tools: everything it needs is in the prompt. Writes
ws.judge_file, which the G12 gate reads."""

from __future__ import annotations

import json

from crucible.agents import runner
from crucible.config import Config
from crucible.models import Candidate
from crucible.workspace import Workspace


def run(
    adapter,
    cfg: Config,
    ws: Workspace,
    cand: Candidate,
    rnd: int,
    *,
    gates: str,
    nearest: str,
    solver_failures: str,
    survivors: str,
) -> dict:
    """The text arguments are already rendered and free of paths and
    timings (see forge), so the prompt is the same in a replay."""
    tests = ws.feature_tests()
    prompt = runner.render(
        "judge",
        {
            "min_score": str(cfg.gates.judge["min_score"]),
            "instruction": ws.instruction.read_text(),
            "requirements": runner.requirements_text(ws.requirements()),
            "feature_test_file": cand.feature_test_file,
            "tests": "\n\n".join(tests.values()),
            "patch": ws.solution.read_text(),
            "gates": gates,
            "nearest_existing": nearest,
            "solver_failures": solver_failures,
            "survivors": survivors,
        },
        adapter.prompts_dir,
    )
    rec = runner.invoke(
        "judge",
        prompt,
        {"base_commit": adapter.base_commit},
        cfg=cfg,
        candidate=cand.id,
        base=runner.AGENTS_CACHE / cand.id / f"judge-{rnd}",
        prepare=lambda cwd: cwd.mkdir(parents=True),
        harvest=lambda cwd: {},
        tools=[],
        allowed=[],
        logs=ws.root / "agent_logs" / f"judge-{rnd}",
    )
    text = rec["output"]["text"]
    data = runner.first_json_object(text) if rec["ok"] else None
    if data is None:
        data = {
            "error": rec.get("error") or "the judge's answer holds no JSON object",
            "raw": text[:2000],
        }
    ws.judge_file.parent.mkdir(parents=True, exist_ok=True)
    ws.judge_file.write_text(json.dumps(data, indent=1) + "\n")
    return rec
