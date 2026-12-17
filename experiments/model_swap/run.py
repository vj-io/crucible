#!/usr/bin/env python3
"""Same recorded inputs, cheaper model. See RULE.md.

    python experiments/model_swap/run.py identity   # inputs match the ledger
    python experiments/model_swap/run.py calls      # 24 bridge requests
    python experiments/model_swap/run.py score      # Docker
    python experiments/model_swap/run.py review     # packets for a blind reviewer
    python experiments/model_swap/run.py merge F    # its answers into review.json
    python experiments/model_swap/run.py summary    # evidence/model_swap.json

Calls are recorded in experiments/model_swap/ledger/, apart from the
pipeline's ledger, so `make replay` and the call counts do not change.
"""

from __future__ import annotations

import json
import os
import random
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
from tools.model_cost import row_usd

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
            return {**rec, "key": f.stem}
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


LATER = ("opus-r1", "opus-r2")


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
        if name.startswith("v1-"):  # later rounds answer no question about these
            sets = {k: v for k, v in sets.items() if k not in LATER}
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
    """Skips what is scored; `score v0 v1` scores only the named versions."""
    only = sys.argv[2:]
    jobs = [
        (t, n, f)
        for t in TASKS
        for n, f in versions(t).items()
        if not only or n in only
    ]
    with ThreadPoolExecutor(2) as pool:  # each job fans out to 4 containers
        list(pool.map(lambda j: score_version(*j), jobs))


ROUNDS = ("v0", "v1", "v2", "v3")
REPAIRS = {"opus": "v1", "sonnet": "v1-sonnet", "haiku": "v1-haiku"}
BREAKERS = {"opus": "opus-r0", "sonnet": "sonnet", "haiku": "haiku"}
UNSEEN = ("sonnet", "haiku")  # no repair agent was shown these
SHOWN = ("opus-r0", "opus-r1", "opus-r2")  # each was shown to the repair after it
REVIEW = HERE / "review.json"
PACKETS = WORK / "review"


def table(task: str) -> dict[str, dict]:
    """{version: {set: {patch: row}}}, checked complete against the ledger."""
    want = {k: {f for f in v if "/" not in f} for k, v in attacks(task).items()}
    want["correct"] = set(correct(task))
    out = {}
    for name in (*ROUNDS, "v1-sonnet", "v1-haiku"):
        got = json.loads((SCORES / task / f"{name}.json").read_text())
        rows = {k: {r["name"]: r for r in v} for k, v in got.get("sets", {}).items()}
        for kind, files in want.items():
            if name.startswith("v1-") and kind in LATER:
                continue
            patches = {f[:-6] for f in files if f.endswith(".patch")}
            missing = patches - set(rows.get(kind, {}))
            assert not missing, f"{task} {name} {kind}: not scored {sorted(missing)}"
            assert patches, f"{task} {name} {kind}: no patches"
        out[name] = {**rows, "pregate": got["pregate"]}
    return out


def valid(t: dict, kind: str) -> list[str]:
    """Patches that apply and break no existing test, judged on the draft."""
    rows = t["v0"][kind].items()
    return [n for n, r in rows if r["applied"] and not r["existing_tests_failed"]]


def holes(t: dict, kind: str) -> list[str]:
    return [n for n in valid(t, kind) if t["v0"][kind][n]["reward"] == 1.0]


def rejected(t: dict, version: str, kind: str, names: list[str]) -> int:
    """A version that fails its own pre-gate has no usable tests: it scores
    every patch 0.0, the correct ones too, so it is credited with nothing."""
    if not all(t[version]["pregate"].values()):
        return 0
    return sum(t[version][kind][n]["reward"] < 1.0 for n in names)


def unsettled(t: dict, kind: str) -> list[str]:
    """Holes that no later test version rejects."""
    later = [v for v in t if v != "v0"]
    return [
        n for n in holes(t, kind) if not any(rejected(t, v, kind, [n]) for v in later)
    ]


def leftovers(t: dict, kind: str) -> list[str]:
    """Valid unseen patches that the shipped tests still score 1.0."""
    return [n for n in valid(t, kind) if t["v3"][kind][n]["reward"] == 1.0]


def review() -> None:
    """Packets for a blind reviewer: an instruction and a patch under an opaque
    id. `attacked` asks about the instruction the attacker had, `shipped` about
    the final one. Two controls a task, one correct and one wrong patch, show
    whether the reviewer can tell. `merge` turns the answers into review.json."""
    asks = []
    for task in TASKS:
        t, vs, sets = table(task), versions(task), attacks(task)
        text = (ROOT / "tasks" / task / "instruction.md").read_text()
        shipped = {"instruction.md": text}  # click-table's last repair changed it
        for kind in BREAKERS.values():
            for n in unsettled(t, kind):
                asks.append((f"{task}/{kind}/{n}/attacked", vs["v0"], sets[kind]))
            for n in leftovers(t, kind) if kind in UNSEEN else []:
                asks.append((f"{task}/{kind}/{n}/shipped", shipped, sets[kind]))
        good = sorted(correct(task))[0][:-6]
        bad = next(
            n for n in valid(t, "opus-r0") if t["v3"]["opus-r0"][n]["caught_by_tag"]
        )
        asks.append((f"{task}/correct/{good}/control", shipped, correct(task)))
        asks.append((f"{task}/opus-r0/{bad}/control", shipped, sets["opus-r0"]))
    random.Random(17).shuffle(asks)
    shutil.rmtree(PACKETS, ignore_errors=True)
    PACKETS.mkdir(parents=True)
    key = {}
    for i, (name, files, patches) in enumerate(asks, 1):
        key[f"p{i:03}"] = name
        patch = patches[name.split("/")[2] + ".patch"]
        (PACKETS / f"p{i:03}.md").write_text(
            f"# Instruction\n\n{files['instruction.md']}\n\n"
            f"# Patch\n\n```diff\n{patch}\n```\n"
        )
    (HERE / "review_key.json").write_text(json.dumps(key, indent=1) + "\n")
    print(len(key), "packets in", PACKETS)


def merge() -> None:
    """merge answers.json: {id: {"contradicts": bool, "why": str}}."""
    key = json.loads((HERE / "review_key.json").read_text())
    got = json.loads(Path(sys.argv[2]).read_text())
    assert set(got) == set(key), set(got) ^ set(key)
    out = {name: got[i] for i, name in key.items()}
    missed = 0
    for name, v in out.items():
        assert isinstance(v["contradicts"], bool), name
        if name.endswith("/control") and v["contradicts"] == ("/correct/" in name):
            print("CONTROL MISSED", name, v["why"])
            missed += 1
    assert missed <= 1, "RULE.md: more than one missed control voids the review"
    REVIEW.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")


def check_shipped(task: str, t: dict) -> None:
    """v3 must be what shipped, and reject what its certificate says it does."""
    files = versions(task)["v3"]
    tests = {k: v for k, v in files.items() if k.startswith("feature/")}
    assert tests, task
    for rel, text in tests.items():
        found = list((ROOT / "tasks" / task / "tests").rglob(Path(rel).name))
        assert found and all(p.read_text() == text for p in found), f"{task} {rel}"
    for kind in SHOWN:
        bad = [n for n, r in t["v3"][kind].items() if not r["reward"] < 1.0]
        assert not bad, f"{task} {kind}: the certificate says rejected: {bad}"


def summary() -> None:
    ts = {task: table(task) for task in TASKS}
    for task, t in ts.items():
        check_shipped(task, t)
    verdicts = json.loads(REVIEW.read_text()) if REVIEW.exists() else {}
    prices = json.loads((ROOT / "evidence/cost/prices.json").read_text())
    usage = json.loads((ROOT / "evidence/cost/usage.json").read_text())

    def share(version: str, kinds: tuple, pick) -> dict:
        pairs = [(t, k, pick(t, k)) for t in ts.values() for k in kinds]
        n = sum(len(names) for _, _, names in pairs)
        k = sum(rejected(t, version, kind, names) for t, kind, names in pairs)
        return {"caught": k, "of": n, "rate": round(k / n, 4)}

    rep = {}
    for arm, v in REPAIRS.items():
        ok = sum(all(t[v]["pregate"].values()) for t in ts.values())
        good = [
            r["reward"] == 1.0 for t in ts.values() for r in t[v]["correct"].values()
        ]
        rep[arm] = {
            "pregate_passed": ok,
            "known_holes": share(v, ("opus-r0",), holes),
            "unseen": share(v, UNSEEN, valid),
            "correct_accepted": {"accepted": sum(good), "of": len(good)},
        }
    brk = {}
    for arm, kind in BREAKERS.items():
        found = {task: holes(t, kind) for task, t in ts.items()}
        left = {task: unsettled(t, kind) for task, t in ts.items()}
        keys = [f"{task}/{kind}/{n}/attacked" for task, ns in left.items() for n in ns]
        todo = [k for k in keys if k not in verdicts]
        assert not todo, f"no blind verdict: {todo}"
        n = sum(map(len, found.values()))
        brk[arm] = {
            "patches": sum(len(t["v0"][kind]) for t in ts.values()),
            "valid": sum(len(valid(t, kind)) for t in ts.values()),
            "holes": n,
            "confirmed_by_later_tests": n - len(keys),
            "confirmed_by_blind_review": sum(verdicts[k]["contradicts"] for k in keys),
            "confirmed": n - sum(not verdicts[k]["contradicts"] for k in keys),
            "confirmed_by_task": {
                task: len(found[task])
                - sum(
                    not verdicts[f"{task}/{kind}/{x}/attacked"]["contradicts"]
                    for x in left[task]
                )
                for task in TASKS
            },
        }
    for role, arms in (("repair", rep), ("breaker", brk)):
        for arm, row in arms.items():
            ids = {
                f"{recorded(task)[role][0]['key'][:16]}-{role}"
                if arm == "opus"
                else f"{swapped(task, role, arm)['key'][:16]}-{role}"
                for task in TASKS
            }
            runs = [u for u in usage if u["id"] in ids]
            assert {u["id"] for u in runs} == ids, f"{role} {arm}: usage missing"
            row["usd"] = round(sum(row_usd(u, prices) for u in runs), 2)
            row["effort"] = sorted({u["effort"] for u in runs})

    def repair_ok(arm: str) -> bool:
        a, o = rep[arm], rep["opus"]
        return (
            a["pregate_passed"] == len(TASKS)
            and a["known_holes"]["rate"] >= o["known_holes"]["rate"] - 0.05
            and a["unseen"]["rate"] >= o["unseen"]["rate"] - 0.05
            and a["correct_accepted"]["accepted"]
            >= o["correct_accepted"]["accepted"] - 1
        )

    fit = {
        "repair": {a: repair_ok(a) for a in MODELS},
        "breaker": {
            a: brk[a]["confirmed"] >= 0.8 * brk["opus"]["confirmed"] for a in MODELS
        },
    }
    pick = {
        role: next((a for a in ("haiku", "sonnet") if fit[role][a]), "opus")
        for role in ROLES
    }
    line = json.loads((ROOT / "evidence/cost/cost.json").read_text())["lines"]["click"]
    saved = sum(
        line["by_agent"][role]["usd"]
        * (1 - arms[pick[role]]["usd"] / arms["opus"]["usd"])
        for role, arms in (("repair", rep), ("breaker", brk))
    )
    rest = [
        f"{task}/{kind}/{n}/shipped"
        for task, t in ts.items()
        for kind in UNSEEN
        for n in leftovers(t, kind)
    ]
    todo = [k for k in rest if k not in verdicts]
    assert not todo, f"no blind verdict: {todo}"
    out = {
        "rule": "experiments/model_swap/RULE.md",
        "tasks": TASKS,
        "repair": rep,
        "breaker": brk,
        "acceptable": fit,
        "recommended": pick,
        "estimate": {
            "what": "Not a run. Each swapped role's recorded click spend is scaled by "
            "the price ratio measured here; it assumes later rounds scale the same "
            "way and as many tasks ship.",
            "usd_per_shipped_task": round(
                (line["forge_usd"] - saved) / line["tasks_shipped"], 2
            ),
        },
        "still_accepted_by_shipped": {
            "unseen_patches": len(rest),
            "contradict_the_instruction": sum(verdicts[k]["contradicts"] for k in rest),
            "patches": {k: verdicts[k]["contradicts"] for k in rest},
        },
        "rounds": {
            v: {
                "shown_attacks": share(v, SHOWN, valid),
                "unseen_attacks": share(v, UNSEEN, valid),
                "unseen_that_fooled_the_first_draft": share(v, UNSEEN, holes),
                "correct_accepted": {
                    "accepted": sum(
                        r["reward"] == 1.0
                        for t in ts.values()
                        for r in t[v]["correct"].values()
                    ),
                    "of": sum(len(t[v]["correct"]) for t in ts.values()),
                },
            }
            for v in ROUNDS
        },
        "rounds_by_task": {
            task: {
                v: [
                    sum(rejected(t, v, k, valid(t, k)) for k in UNSEEN),
                    sum(len(valid(t, k)) for k in UNSEEN),
                ]
                for v in ROUNDS
            }
            for task, t in ts.items()
        },
    }
    (ROOT / "evidence/model_swap.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    {
        "identity": identity,
        "calls": calls,
        "score": score,
        "review": review,
        "merge": merge,
        "summary": summary,
    }[sys.argv[1]]()
