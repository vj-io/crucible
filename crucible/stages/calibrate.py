"""F18: difficulty from measured agent solve rates.

For every shipped candidate the blind solver of G5 runs `attempts` times on
each model in `calibration.models`: the same prompt, the same workdir (the
baseline checkout and instruction.md only, CLAUDE.md rule 6), each call
under its own ledger key. Each patch is scored by the task's own verifier,
as G5 scores; an attempt solves the task when its reward is 1.0. The overall
rate over every model and attempt maps to a difficulty (`difficulty`, fixed
before the first run; docs/DECISIONS.md), which `package` writes into
task.toml.

Writes evidence/<task>/calibration.json (one row per attempt) and
evidence/calibration.json (the set).
"""

from __future__ import annotations

import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from crucible.agents import solver
from crucible.config import Config, Dirs
from crucible.gates._scoring import score_patches
from crucible.models import Candidate
from crucible.workspace import Workspace

AGENT = "calibration"  # the ledger's agent name, apart from the forge's solver
KIND = AGENT  # ws.attacks(KIND) holds the attempts' patches
EVIDENCE = "calibration.json"
CALLS_IN_PARALLEL = 6  # the bridge host services six requests at once
RULE = (
    "overall rate = attempts scoring 1.0 / attempts evaluated, over every model "
    "and attempt; easy if >= 2/3, medium if >= 1/3, otherwise hard; unknown if "
    "fewer than half the planned attempts were evaluated (docs/DECISIONS.md)"
)
# A model error that is the model's own outcome: it changed no source.
MODEL_OUTCOME_ERRORS = ("harvest:",)
# A scoring result that says nothing about the patch.
INFRA_REASONS = ("could not read verifier logs",)


def difficulty(solved: int, evaluated: int, planned: int) -> str:
    """Thirds of the overall solve rate, in integers so 2/3 is exact."""
    if evaluated == 0 or 2 * evaluated < planned:
        return "unknown"
    if 3 * solved >= 2 * evaluated:
        return "easy"
    if 3 * solved >= evaluated:
        return "medium"
    return "hard"


def call_inputs(adapter, instruction: str, model: str, attempt: int) -> dict:
    """The ledger inputs of one attempt. The calibration model and attempt
    keep it apart from every other attempt and from the forge's own solver
    calls (whose inputs carry no `calibration`)."""
    return {
        "base_commit": adapter.base_commit,
        "instruction": instruction,
        "calibration": {"model": model, "attempt": attempt},
    }


def _stem(model: str, attempt: int) -> str:
    return f"{model}-{attempt}"


def _attempt(adapter, cfg: Config, ws: Workspace, cid: str, model: str, n: int):
    instruction = ws.instruction.read_text()
    return solver.solve(
        adapter,
        cfg,
        cid,
        instruction,
        call_inputs(adapter, instruction, model, n),
        agent=AGENT,
        model=model,
        logs=ws.root / "agent_logs" / f"{AGENT}-{_stem(model, n)}",
    )


def _row(model: str, n: int, rec: dict, result) -> dict:
    error = str(rec.get("error") or "")
    reward = result.reward if result is not None else None
    excluded = None
    if not rec["ok"] and not error.startswith(MODEL_OUTCOME_ERRORS):
        excluded = f"model call failed: {error[:200]}"
    elif result is not None and result.reason.startswith(INFRA_REASONS):
        excluded = f"scoring failed: {result.reason[:200]}"
    return {
        "model": model,
        "attempt": n,
        "reward": reward,
        "solved": excluded is None and reward == 1.0,
        "excluded": excluded,
        "reason": (result.reason if result is not None else error)[:300],
        "seconds": rec.get("seconds"),
        "ledger_key": rec["key"],
        "model_resolved": rec.get("model_resolved"),
    }


def summarise(rows: list[dict], models: list[str], attempts: int) -> dict:
    counted = [r for r in rows if not r["excluded"]]

    def rate(rs: list[dict]) -> dict:
        solved = sum(r["solved"] for r in rs)
        return {"solved": solved, "evaluated": len(rs), "rate": f"{solved}/{len(rs)}"}

    overall = rate(counted)
    planned = len(models) * attempts
    return {
        "per_model": {m: rate([r for r in counted if r["model"] == m]) for m in models},
        "overall": overall,
        "planned": planned,
        "excluded": len(rows) - len(counted),
        "difficulty": difficulty(overall["solved"], overall["evaluated"], planned),
    }


def _task(adapter, cfg: Config, dirs: Dirs, cand: Candidate, pool) -> dict:
    ws = Workspace(dirs.work / cand.id)
    cal = cfg.calibration
    units = [(m, n) for m in cal.models for n in range(1, cal.attempts + 1)]
    futures = [pool.submit(_attempt, adapter, cfg, ws, cand.id, m, n) for m, n in units]
    recs = [f.result() for f in futures]
    d = ws.attacks(KIND)
    if d.exists():  # patches come from the ledger records, never a stale run
        shutil.rmtree(d)
    d.mkdir(parents=True)
    for (m, n), rec in zip(units, recs, strict=True):
        patch = rec["output"]["files"].get("solution.patch")
        if rec["ok"] and patch:
            (d / f"{_stem(m, n)}.patch").write_text(patch)
    scored = {row.name: row.result for row in score_patches(adapter, ws, KIND)}
    rows = [
        _row(m, n, rec, scored.get(_stem(m, n)))
        for (m, n), rec in zip(units, recs, strict=True)
    ]
    out = {
        "task": cand.id,
        "models": cal.models,
        "attempts": cal.attempts,
        "rule": RULE,
        **summarise(rows, cal.models, cal.attempts),
        "rows": rows,
    }
    _write(dirs.evidence / cand.id / EVIDENCE, out)
    return out


def _selected(adapter, dirs: Dirs, cands: list[Candidate]) -> list[Candidate]:
    """The candidates the set will ship. Package's set gate drops a task that
    changes a symbol an earlier-planned task changes (G16); calibrate runs
    before it, so it applies the same selection. Otherwise a fresh replay,
    where that task is still "shipped" here, would ask the ledger for calls
    the recorded run never made."""
    from crucible.stages.package import pick_distinct  # package imports this module

    order = sorted(cands, key=lambda c: (c.slot.id, c.id))
    keep, _ = pick_distinct(
        [
            (
                c.id,
                adapter.changed_symbols(
                    Workspace(dirs.work / c.id).solution.read_text()
                ),
            )
            for c in order
        ]
    )
    return [c for c in cands if c.id in keep]


def calibrate(adapter, cfg: Config, dirs: Dirs) -> dict:
    """Calibrate every shipped candidate under work/; returns the set
    summary written to evidence/calibration.json."""
    cal = cfg.calibration
    if not cal.models or cal.attempts < 1:
        raise ValueError("calibration needs models and attempts >= 1 (config)")
    cands = _selected(
        adapter,
        dirs,
        [
            c
            for f in sorted(dirs.work.glob("*/candidate.json"))
            if (c := Candidate.model_validate_json(f.read_text())).status == "shipped"
        ],
    )
    with (
        ThreadPoolExecutor(max_workers=CALLS_IN_PARALLEL) as calls,
        ThreadPoolExecutor(max_workers=max(1, len(cands))) as tasks,
    ):
        results = list(tasks.map(lambda c: _task(adapter, cfg, dirs, c, calls), cands))
    rows = [r for t in results for r in t["rows"]]
    per_call = {
        m: {
            "calls": len(rs := [r for r in rows if r["model"] == m]),
            "seconds": round(sum(r["seconds"] or 0 for r in rs), 2),
        }
        for m in cal.models
    }
    summary = {
        "models": cal.models,
        "attempts": cal.attempts,
        "rule": RULE,
        "tasks": {
            t["task"]: {k: v for k, v in t.items() if k not in ("task", "rows")}
            for t in results
        },
        "per_model": summarise(rows, cal.models, cal.attempts * len(results))[
            "per_model"
        ],
        "calls": per_call,
        "difficulty_counts": {
            d: sum(t["difficulty"] == d for t in results)
            for d in ("easy", "medium", "hard", "unknown")
        },
    }
    _write(dirs.evidence / EVIDENCE, summary)
    return summary


def load(dirs: Dirs, task_id: str) -> dict | None:
    f = dirs.evidence / task_id / EVIDENCE
    return json.loads(f.read_text()) if f.is_file() else None


def source_text(cal: dict) -> str:
    """task.toml's difficulty_source: models, attempts and rates."""
    per = ", ".join(f"{m} {v['rate']}" for m, v in cal["per_model"].items())
    return (
        f"measured: {cal['overall']['rate']} blind-solver attempts scored 1.0 "
        f"({per}; {cal['attempts']} per model); {cal['rule']}"
    )


def certificate_fields(cal: dict | None, task_id: str) -> dict:
    """The certificate's solve_rates, difficulty and calibration entries."""
    if not cal:
        return {}
    return {
        "solve_rates": {m: v["rate"] for m, v in cal["per_model"].items()},
        "difficulty": cal["difficulty"],
        "calibration": {
            "models": cal["models"],
            "attempts": cal["attempts"],
            "overall": cal["overall"]["rate"],
            "excluded": cal["excluded"],
            "rule": cal["rule"],
            "ledger_keys": [r["ledger_key"] for r in cal["rows"]],
            "evidence": f"evidence/{task_id}/{EVIDENCE}",
        },
    }


def total(solve_rates: list[dict[str, str]]) -> dict[str, str]:
    """{model: "solved/evaluated"} summed over tasks, for the headline."""
    sums: dict[str, list[int]] = {}
    for rates in solve_rates:
        for m, r in rates.items():
            s, e = (int(x) for x in r.split("/"))
            acc = sums.setdefault(m, [0, 0])
            acc[0] += s
            acc[1] += e
    return {m: f"{s}/{e}" for m, (s, e) in sums.items()}


def _write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1) + "\n")
