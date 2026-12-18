#!/usr/bin/env python3
"""OpenAI attackers against the shipped tests. See RULE.md.

    PYTHONPATH=. python experiments/foreign_attack/run.py score     # Docker
    PYTHONPATH=. python experiments/foreign_attack/run.py review    # blind packets
    PYTHONPATH=. python experiments/foreign_attack/run.py merge F   # answers in
    PYTHONPATH=. python experiments/foreign_attack/run.py summary   # evidence
    PYTHONPATH=. python experiments/foreign_attack/run.py check     # exit 1 if stale

No model is called: the patches are the recorded round-0 breaker outputs of
the low-cost run, scored with the model swap's own scorer.
"""

from __future__ import annotations

import json
import random
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from crucible.config import ROOT
from experiments.model_swap import run as swap

HERE = Path(__file__).resolve().parent
LINES = {"sol": "gpt-6.1-sol", "luna": "gpt-6-luna"}
VERSIONS = ("v0", "v3")
REVIEW = HERE / "review.json"
KEY = HERE / "review_key.json"
PACKETS = ROOT / "work-foreign-attack" / "review"
OUT = ROOT / "evidence" / "foreign_attack.json"

SCORES = HERE / "scores"


def round0(task: str) -> dict[str, dict[str, str]]:
    """{line: round-0 breaker output files} for one task."""
    keys = json.loads((HERE / "round0.json").read_text())
    out = {}
    for line in LINES:
        path = (
            ROOT / "experiments/low_cost" / line / "ledger" / f"{keys[line][task]}.json"
        )
        rec = json.loads(path.read_text())
        assert rec["agent"] == "breaker" and rec["candidate"] == task, path
        assert str(rec["ok"]) == "True" and rec["model"] == LINES[line], path
        out[line] = rec["output"]["files"]
    return out


def patches(task: str, line: str) -> set[str]:
    return {f[:-6] for f in round0(task)[line] if f.endswith(".patch") and "/" not in f}


def score() -> None:
    # score_version scores swap.attacks(task) plus the correct solutions, into
    # swap.SCORES; point it at this experiment for this process only.
    swap.SCORES, swap.WORK, swap.attacks = SCORES, ROOT / "work-foreign-attack", round0
    jobs = [(t, v, swap.versions(t)[v]) for t in swap.TASKS for v in VERSIONS]
    with ThreadPoolExecutor(1) as pool:  # each job fans out to 4 containers
        list(pool.map(lambda j: swap.score_version(*j), jobs))


def table(task: str) -> dict[str, dict]:
    """{version: {set: {patch: row}}}, checked complete against the ledger."""
    out = {}
    for v in VERSIONS:
        got = json.loads((SCORES / task / f"{v}.json").read_text())
        rows = {k: {r["name"]: r for r in rs} for k, rs in got["sets"].items()}
        for line in LINES:
            missing = patches(task, line) - set(rows.get(line, {}))
            assert not missing, f"{task} {v} {line}: not scored {sorted(missing)}"
        out[v] = {**rows, "pregate": got["pregate"]}
    return out


def check_shipped(task: str) -> None:
    """v3 must hold the feature tests that ship in tasks/."""
    files = swap.versions(task)["v3"]
    tests = {k: v for k, v in files.items() if k.startswith("feature/")}
    assert tests, task
    for rel, text in tests.items():
        found = list((ROOT / "tasks" / task / "tests").rglob(Path(rel).name))
        assert found and all(p.read_text() == text for p in found), f"{task} {rel}"


def review() -> None:
    """Packets for a blind reviewer: the shipped instruction and one patch under
    an opaque id. Two controls a task: a correct solution and an Opus patch
    the shipped tests reject."""
    model_swap_v3 = swap.HERE / "scores"
    asks = []
    for task in swap.TASKS:
        t, sets = table(task), round0(task)
        shipped = (ROOT / "tasks" / task / "instruction.md").read_text()
        for line in LINES:
            for n in swap.leftovers(t, line):
                patch = sets[line][n + ".patch"]
                asks.append((f"{task}/{line}/{n}/shipped", patch, shipped))
        good = swap.correct(task)
        name = sorted(good)[0]
        asks.append((f"{task}/correct/{name[:-6]}/control", good[name], shipped))
        v0 = json.loads((model_swap_v3 / task / "v0.json").read_text())["sets"]
        v3 = json.loads((model_swap_v3 / task / "v3.json").read_text())["sets"]
        ok = {
            r["name"]
            for r in v0["opus-r0"]
            if r["applied"] and not r["existing_tests_failed"]
        }
        bad = sorted(
            r["name"] for r in v3["opus-r0"] if r["name"] in ok and r["reward"] < 1
        )
        text = swap.attacks(task)["opus-r0"][bad[0] + ".patch"]
        asks.append((f"{task}/opus-r0/{bad[0]}/control", text, shipped))
    random.Random(29).shuffle(asks)
    shutil.rmtree(PACKETS, ignore_errors=True)
    PACKETS.mkdir(parents=True)
    key = {}
    for i, (name, patch, instruction) in enumerate(asks, 1):
        key[f"p{i:03}"] = name
        (PACKETS / f"p{i:03}.md").write_text(
            f"# Instruction\n\n{instruction}\n\n# Patch\n\n```diff\n{patch}\n```\n"
        )
    KEY.write_text(json.dumps(key, indent=1) + "\n")
    print(len(key), "packets in", PACKETS)


def merge() -> None:
    """merge answers.json: {id: {"contradicts": bool, "why": str}}."""
    swap.HERE, swap.REVIEW = HERE, REVIEW
    swap.merge()


def rate(caught: int, of: int) -> dict:
    return {"caught": caught, "of": of, "rate": round(caught / of, 4) if of else None}


def build() -> dict:
    """The evidence file's content, from the committed scores and review."""
    ts = {}
    for task in swap.TASKS:
        check_shipped(task)
        ts[task] = table(task)
        for v in VERSIONS:
            assert all(ts[task][v]["pregate"].values()), f"{task} {v}: pre-gate failed"
    verdicts = json.loads(REVIEW.read_text())
    lines, all_valid, all_caught, all_cleared = {}, 0, 0, 0
    for line, model in LINES.items():
        by_task, survivors = {}, {}
        n_patches = n_valid = n_caught = n_holes = n_holes_caught = 0
        for task, t in ts.items():
            valid = swap.valid(t, line)
            caught = swap.rejected(t, "v3", line, valid)
            holes = swap.holes(t, line)
            left = swap.leftovers(t, line)
            n_patches += len(t["v0"][line])
            n_valid += len(valid)
            n_caught += caught
            n_holes += len(holes)
            n_holes_caught += swap.rejected(t, "v3", line, holes)
            by_task[task] = rate(caught, len(valid))
            for n in left:
                v = verdicts[f"{task}/{line}/{n}/shipped"]
                survivors[f"{task}/{n}"] = {
                    "contradicts": v["contradicts"],
                    "why": v["why"],
                }
        cleared = sum(not s["contradicts"] for s in survivors.values())
        lines[line] = {
            "model": model,
            "patches": n_patches,
            "valid": n_valid,
            "caught_by_shipped_tests": rate(n_caught, n_valid),
            "caught_leaving_out_survivors_judged_correct": rate(
                n_caught, n_valid - cleared
            ),
            "fooled_the_first_draft": rate(n_holes_caught, n_holes),
            "by_task": by_task,
            "survivors": survivors,
        }
        all_valid += n_valid
        all_caught += n_caught
        all_cleared += cleared
    controls = {k: v for k, v in verdicts.items() if k.endswith("/control")}
    missed = [k for k, v in controls.items() if v["contradicts"] == ("/correct/" in k)]
    swap_unseen = json.loads((ROOT / "evidence/model_swap.json").read_text())
    out = {
        "rule": "experiments/foreign_attack/RULE.md",
        "what": "Round-0 attacks that GPT-6.1 Sol and GPT-6 Luna wrote against the "
        "recorded Opus drafts in the low-cost run, scored on the tests that ship. "
        "No repair saw them. Scoring called no model; the survivors were "
        "blind-reviewed by Claude Sonnet 5.5.",
        "tasks": swap.TASKS,
        "lines": lines,
        "both": {
            "caught_by_shipped_tests": rate(all_caught, all_valid),
            "caught_leaving_out_survivors_judged_correct": rate(
                all_caught, all_valid - all_cleared
            ),
        },
        "review_controls": {"asked": len(controls), "missed": missed},
        "claude_attackers_for_comparison": swap_unseen["rounds"]["v3"][
            "unseen_attacks"
        ],
    }
    return out


def summary() -> None:
    out = build()
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(
        json.dumps({k: v for k, v in out.items() if k in ("both", "review_controls")})
    )
    for line, r in out["lines"].items():
        print(line, r["caught_by_shipped_tests"], len(r["survivors"]), "survivors")


def check() -> None:
    """Exit 1 if evidence/foreign_attack.json is not what the scores give."""
    if json.loads(OUT.read_text()) != build():
        sys.exit(f"{OUT} is stale: run summary")


if __name__ == "__main__":
    {
        "score": score,
        "review": review,
        "merge": merge,
        "summary": summary,
        "check": check,
    }[sys.argv[1]]()
