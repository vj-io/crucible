#!/usr/bin/env python3
"""Same recorded inputs, cheaper model. See RULE.md.

    python experiments/model_swap/run.py identity   # inputs match the ledger
    python experiments/model_swap/run.py calls      # 24 bridge requests
    python experiments/model_swap/run.py score      # Docker
    python experiments/model_swap/run.py summary    # evidence/model_swap.json

Calls are recorded in experiments/model_swap/ledger/, apart from the
pipeline's ledger, so `make replay` and the call counts do not change.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from crucible import ledger
from crucible.adapters import get_adapter
from crucible.agents import breaker, repair
from crucible.agents.setter import install
from crucible.config import ROOT, Dirs, load_config
from crucible.gates import pregate
from crucible.gates._scoring import caught_by_tag, score_patches
from crucible.models import Candidate
from crucible.stages.forge import _Pipeline
from crucible.stages.lists import derive_lists
from crucible.workspace import Workspace

HERE = Path(__file__).resolve().parent
WORK = ROOT / "work-model-swap"
SCORES = HERE / "scores"
MODELS = {"sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}
ROLES = ("breaker", "repair")
FAILED = ("\n## What failed (round 1)\n\n", "\n\n## What to change, by failure")

cfg = load_config()
adapter = get_adapter("click")
TASKS = sorted(p.name for p in (ROOT / "tasks").iterdir() if p.is_dir())


def recorded(task: str) -> dict[str, list[dict]]:
    """The task's ledger records by agent, in call order."""
    cand = json.loads((ROOT / "evidence" / task / "candidate.json").read_text())
    out: dict[str, list[dict]] = {}
    for k in cand["ledger_keys"]:
        rec = json.loads((ROOT / "ledger" / f"{k}.json").read_text())
        out.setdefault(rec["agent"], []).append({**rec, "key": k})
    return out


def failure_text(key: str) -> str:
    """The gate failures the recorded repair call was shown."""
    saved = HERE / "failures" / f"{key[:16]}.md"
    if not saved.exists():
        done = ROOT / ".cache" / "bridge" / "done" / f"{key[:16]}-repair.prompt.md"
        prompt = done.read_text()
        saved.parent.mkdir(exist_ok=True)
        saved.write_text(prompt.split(FAILED[0], 1)[1].split(FAILED[1], 1)[0])
    return saved.read_text()


def workspace(task: str, name: str, files: dict[str, str]) -> tuple:
    """A fresh workspace holding one version of the task's files. The
    candidate id carries the arm: it names the agent's scratch folder."""
    ws = Workspace(WORK / f"{task}--{name}")
    shutil.rmtree(ws.root, ignore_errors=True)
    ws.root.mkdir(parents=True)
    install(ws, files)
    cand = Candidate.model_validate_json(
        (ROOT / "evidence" / task / "candidate.json").read_text()
    )
    cand.id = f"{task}--{name}"
    return ws, cand


def ask(task: str, role: str, arm: str, model: str) -> dict:
    recs = recorded(task)
    ws, cand = workspace(task, f"{role}-{arm}", recs["setter"][0]["output"]["files"])
    c = cfg.model_copy(deep=True)
    setattr(c.agents.models, role, model)
    if role == "breaker":
        return breaker.run(adapter, c, ws, cand, 0)
    first = recs["repair"][0]
    gates = [g.strip() for g in cand.repairs[0]["gate"].split(",")]
    return repair.run(adapter, c, ws, cand, 1, gates, failure_text(first["key"]))


def identity() -> None:
    os.environ["CRUCIBLE_MODE"] = "replay"  # a miss raises, no model can run
    for task in TASKS:
        for role in ROLES:
            rec = ask(task, role, "opus", getattr(cfg.agents.models, role))
            want = recorded(task)[role][0]["key"]
            assert rec["key"] == want, f"{task} {role}: {rec['key']} != {want}"
            print(f"{task} {role}: recorded Opus key rebuilt {want[:16]}")


def calls() -> None:
    os.environ["CRUCIBLE_MODE"] = "record"
    ledger.LEDGER_DIR = HERE / "ledger"
    jobs = [(t, r, a, m) for r in ROLES for a, m in MODELS.items() for t in TASKS]
    with ThreadPoolExecutor(12) as pool:
        for job, rec in zip(jobs, pool.map(lambda j: ask(*j), jobs), strict=True):
            files = len(rec["output"]["files"])
            print(*job[:3], rec["ok"], rec["error"], files, rec["seconds"], flush=True)


def swapped(task: str, role: str, arm: str) -> dict | None:
    for f in sorted((HERE / "ledger").glob("*.json")):
        rec = json.loads(f.read_text())
        if rec["candidate"] == f"{task}--{role}-{arm}":
            return rec
    return None


def attacks(task: str) -> dict[str, dict[str, str]]:
    """{set name: breaker output files}. `opus-r1` etc. are later rounds."""
    out = {
        f"opus-r{i}": rec["output"]["files"]
        for i, rec in enumerate(recorded(task)["breaker"])
    }
    for arm in MODELS:
        rec = swapped(task, "breaker", arm)
        out[arm] = rec["output"]["files"] if rec and rec["ok"] else {}
    return out


def correct(task: str) -> dict[str, str]:
    """Independent solutions that score 1.0 on the shipped tests."""
    out = {}
    cal = json.loads((ROOT / "evidence" / task / "calibration.json").read_text())
    for r in cal["rows"]:
        if r["solved"]:
            rec = json.loads((ROOT / "ledger" / f"{r['ledger_key']}.json").read_text())
            out[f"cal-{r['model']}-{r['attempt']}.patch"] = rec["output"]["files"][
                "solution.patch"
            ]
    d = ROOT / "evidence" / task / "second_solutions"
    for name, row in json.loads((d / "manifest.json").read_text()).items():
        if row.get("reward") == 1.0:
            out[f"second-{name}"] = (d / name).read_text()
    return out


def versions(task: str) -> dict[str, dict[str, str] | None]:
    recs = recorded(task)
    out = {"v0": recs["setter"][0]["output"]["files"]}
    for i, rec in enumerate(recs["repair"][:3], 1):
        out[f"v{i}"] = rec["output"]["files"]
    for arm in MODELS:
        rec = swapped(task, "repair", arm)
        out[f"v1-{arm}"] = rec["output"]["files"] if rec and rec["ok"] else None
    return out


def score_version(task: str, name: str, files: dict[str, str] | None) -> None:
    target = SCORES / task / f"{name}.json"
    if target.exists():
        return
    out: dict = {"task": task, "version": name, "usable": files is not None}
    if files is not None:
        ws, cand = workspace(task, f"score-{name}", files)
        _Pipeline(adapter, cfg, Dirs(), ws, cand).refresh()
        gates = [derive_lists(adapter, ws, cand, cfg.gates.determinism_runs)]
        gates = gates[0] if isinstance(gates[0], list) else gates
        gates += pregate.run(adapter, ws, cand, 1)
        out["pregate"] = {g.gate: g.passed for g in gates}
        sets = {**attacks(task), "correct": correct(task)}
        out["sets"] = {}
        for kind, patches in sets.items():
            d = ws.attacks(kind)
            d.mkdir(parents=True)
            for rel, text in patches.items():
                if "/" not in rel:
                    (d / rel).write_text(text)
            out["sets"][kind] = [
                {
                    "name": row.name,
                    "violates": row.meta.get("violates"),
                    "reward": row.result.reward,
                    "applied": row.result.applied,
                    "existing_tests_failed": row.result.p2p_failed_count,
                    "feature_tests_failed": len(row.result.f2p_failed),
                    "caught_by_tag": caught_by_tag(
                        adapter, row.result, row.meta.get("violates")
                    ),
                    "reason": row.result.reason[:200],
                }
                for row in score_patches(adapter, ws, kind)
            ]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, indent=1) + "\n")
    print(task, name, out.get("pregate"), flush=True)


def score() -> None:
    jobs = [(t, n, f) for t in TASKS for n, f in versions(t).items()]
    with ThreadPoolExecutor(2) as pool:  # each job fans out to 4 containers
        list(pool.map(lambda j: score_version(*j), jobs))


if __name__ == "__main__":
    {"identity": identity, "calls": calls, "score": score}[sys.argv[1]]()
