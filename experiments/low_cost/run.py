#!/usr/bin/env python3
"""The whole attack-and-repair loop on cheaper models from another provider.
See RULE.md.

    python experiments/low_cost/run.py forge sol [task ...]   # models + Docker
    python experiments/low_cost/run.py score sol              # Docker
    python experiments/low_cost/run.py audit                  # paths the agents used
    python experiments/low_cost/run.py summary                # evidence/low_cost.json

Every candidate starts from the recorded Opus draft of its task and goes
through the pipeline's own loop (crucible.stages.forge), gates unchanged.
Calls are recorded in experiments/low_cost/<line>/ledger/, apart from the
pipeline's ledger.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from crucible import ledger
from crucible.adapters import get_adapter
from crucible.agents import runner
from crucible.config import ROOT, Dirs, load_config
from crucible.models import Candidate
from crucible.stages import forge as forge_stage
from crucible.stages import plan as plan_stage
from experiments.model_swap import run as swap
from tools.model_cost import usd

HERE = Path(__file__).resolve().parent
WORK = ROOT / "work-low-cost"
SOL, LUNA = "gpt-6.1-sol", "gpt-6-luna"
# Opus's four jobs go to the line's main model, Sonnet's two to Luna.
LINES = {"sol": (SOL, LUNA), "luna": (LUNA, LUNA)}

adapter = get_adapter("click")


def config(line: str):
    cfg = load_config().model_copy(deep=True)
    main, light = LINES[line]
    cfg.agents.runner = "codex-cli"
    cfg.agents.effort = "xhigh"  # the Opus line's setting
    for role in ("breaker", "judge", "repair"):
        setattr(cfg.agents.models, role, main)
    for role in ("ablator", "solver"):
        setattr(cfg.agents.models, role, light)
    return cfg


def drafts() -> dict[str, dict]:
    """{slot id: the recorded setter call}, for every planned slot."""
    out = {}
    for f in sorted((ROOT / "ledger").glob("*.json")):
        rec = json.loads(f.read_text())
        if rec["agent"] == "setter" and rec["candidate"].startswith("click-s"):
            slot = rec["candidate"].removeprefix("click-")
            assert slot not in out, f"two drafts for {slot}"
            out[slot] = {**rec, "key": f.stem}
    return out


LIMIT = "usage limit"


def meter(line: str) -> None:
    """Log every codex run, failed ones too: the ledger keeps only the last
    try of a call, and the cost of all of them counts."""
    run_codex, invoke = runner.run_codex, runner.invoke
    lock, now = threading.Lock(), threading.local()
    logs = WORK / line / "codex-logs"
    logs.mkdir(parents=True, exist_ok=True)

    def metered_invoke(agent, *args, **kw):
        now.call = {"candidate": kw["candidate"], "agent": agent}
        rec = invoke(agent, *args, **kw)
        while LIMIT in (rec["error"] or ""):  # the login's quota, not the model
            time.sleep(600)
            rec = invoke(agent, *args, **kw)  # the ledger repeats failed calls
        return rec

    def metered_run(prompt_file, cwd, model, *, log_dir, **kw):
        res = run_codex(prompt_file, cwd, model, log_dir=log_dir, **kw)
        with lock:
            n = len(list(logs.glob("*.jsonl"))) + 1
            name = f"{n:04}-{now.call['candidate']}-{now.call['agent']}.jsonl"
            events = (log_dir / "stdout.json").read_text(errors="replace")
            (logs / name).write_text(f"{cwd}\n{events}")
            row = {"n": n, **now.call, "model": model, "ok": res.ok}
            row |= {"effort": kw["effort"], "error": res.error}
            row |= {"seconds": res.seconds, "usage": res.usage}
            with open(HERE / line / "calls.jsonl", "a") as f:
                f.write(json.dumps(row) + "\n")
        return res

    runner.run_codex, runner.invoke = metered_run, metered_invoke


def forge(line: str, only: list[str]) -> None:
    os.environ["CRUCIBLE_MODE"] = "record"
    os.environ.pop("CRUCIBLE_RUNNER", None)
    (HERE / line).mkdir(exist_ok=True)
    ledger.LEDGER_DIR = HERE / line / "ledger"
    runner.AGENTS_CACHE = WORK / line / "agents"
    meter(line)
    cfg, dirs = config(line), Dirs(out=WORK / line)
    slots = {s.id: s for s in plan_stage.load(Dirs())}
    todo = []
    for sid, rec in drafts().items():
        slug = json.loads(rec["output"]["files"]["meta.json"])["slug"]
        if only and f"click-{slug}" not in only:
            continue
        todo.append(forge_stage._adopt_new(adapter, cfg, dirs, slots[sid], rec, {}))
    with ThreadPoolExecutor(cfg.budgets.candidates_in_parallel) as pool:
        jobs = [
            pool.submit(forge_stage._run_pipeline, adapter, cfg, dirs, ws, c)
            for ws, c in todo
        ]
        for job in jobs:
            cand: Candidate = job.result()
            print(cand.id, cand.status, cand.reject_gate, flush=True)


def final(line: str, task: str) -> Candidate:
    path = WORK / line / "work" / task / "candidate.json"
    return Candidate.model_validate_json(path.read_text())


def score(line: str) -> None:
    """The line's final tests against the model swap's patch sets, with the
    model swap's own scorer."""
    swap.SCORES, swap.WORK = HERE / line / "scores", WORK / line / "score"
    for task in swap.TASKS:
        cand = final(line, task)
        assert cand.status != "draft", f"{task}: the loop has not finished"
        if cand.status != "shipped":
            print(task, "not shipped:", cand.reject_gate, cand.reject_reason)
            continue
        setter = WORK / line / "work" / task / "setter"
        files = {
            p.relative_to(setter).as_posix(): p.read_text()
            for p in sorted(setter.rglob("*"))
            if p.is_file() and p.name != "repairs.log"
        }
        swap.score_version(task, "final", files)


# Where a command may point besides the agent's own checkout.
SYSTEM = ("/bin/", "/usr/", "/dev/null", "/tmp/", "/private/tmp/", "/private/var/")
PATHS = re.compile(
    r"(?<![\w.<:/*])(?:/(?:Users|private|tmp|var|etc|opt|usr|bin|dev)/?[^\s'\"|;)&]*"
    r"|/(?=\s|$|['\"])|(?:\.\./)+[^\s'\"|;)&]*|\.\.(?=\s|$|['\"])|~/?[^\s'\"|;)&]*)"
)


def audit() -> dict[str, list[str]]:
    """Commands that name a path outside the agent's checkout, by call."""
    out: dict[str, list[str]] = {}
    commands = 0
    for log in sorted(WORK.rglob("codex-logs/*.jsonl")):
        cwd, *lines = log.read_text(errors="replace").splitlines()
        for line in lines:
            try:
                item = json.loads(line).get("item") or {}
            except json.JSONDecodeError:
                continue
            if item.get("type") != "command_execution" or item["exit_code"] is None:
                continue
            commands += 1
            shell = item["command"].removeprefix("/bin/zsh -lc ")
            bad = [
                p
                for p in PATHS.findall(shell)
                if not p.startswith((cwd, *SYSTEM)) and not Path(p).name == "..."
            ]
            if bad:
                out.setdefault(f"{log.parts[-3]}/{log.name}", []).append(shell[:300])
    print(
        f"{commands} commands read, {sum(map(len, out.values()))} name an outside path"
    )
    for call, shells in out.items():
        print(call, *shells, sep="\n    ")
    return out


def call_usd(row: dict, models: dict) -> float:
    """Input that did not come from the cache is priced as a cache write, the
    dearer of the two: Codex does not say which it was."""
    u = row["usage"]
    if not u:
        return 0.0  # refused before any token was used
    cached = u["cached_input_tokens"]
    tokens = {"cache_write": u["input_tokens"] - cached, "cache_read": cached}
    return usd({**tokens, "output": u["output_tokens"]}, models[row["model"]])


def summary() -> None:
    prices = json.loads((ROOT / "evidence/cost/prices_openai.json").read_text())
    base = json.loads((ROOT / "evidence/model_swap.json").read_text())
    cost = json.loads((ROOT / "evidence/cost/cost.json").read_text())["lines"]["click"]
    ids = [
        f"click-{json.loads(r['output']['files']['meta.json'])['slug']}"
        for r in drafts().values()
    ]
    # Like for like: the six common tasks, each with its own recorded draft.
    slot = {
        t: json.loads((ROOT / "tasks" / t / "certificate.json").read_text())["slot"][
            "id"
        ]
        for t in swap.TASKS
    }
    opus_drafts = sum(cost["by_candidate"][f"click-{s}"]["usd"] for s in slot.values())
    opus_loop = sum(cost["by_candidate"][t]["usd"] for t in swap.TASKS)
    shipped_v3 = {t: swap.table(t) for t in swap.TASKS}
    n_unseen = {
        t: sum(len(swap.valid(v, k)) for k in swap.UNSEEN)
        for t, v in shipped_v3.items()
    }
    n_shown = {
        t: sum(len(swap.valid(v, k)) for k in swap.SHOWN) for t, v in shipped_v3.items()
    }
    lines = {}
    for line in LINES:
        if not (HERE / line / "calls.jsonl").exists():
            continue
        calls = [json.loads(x) for x in open(HERE / line / "calls.jsonl")]
        done = {
            cid: final(line, cid)
            for cid in ids
            if (WORK / line / "work" / cid / "candidate.json").exists()
        }
        common = {t: done[t] for t in swap.TASKS}
        unfinished = [c for c, v in common.items() if v.status == "draft"]
        assert not unfinished, f"{line}: unfinished {unfinished}"
        ok = [t for t in swap.TASKS if done[t].status == "shipped"]
        unseen, shown, right = {}, {}, {}
        for t in ok:
            got = json.loads((HERE / line / "scores" / t / "final.json").read_text())
            assert all(got["pregate"].values()), f"{line} {t}: {got['pregate']}"
            rows = {k: {r["name"]: r for r in v} for k, v in got["sets"].items()}

            def caught(kinds, t=t, rows=rows) -> int:
                return sum(
                    rows[k][n]["reward"] < 1.0
                    for k in kinds
                    for n in swap.valid(shipped_v3[t], k)
                )

            unseen[t], shown[t] = caught(swap.UNSEEN), caught(swap.SHOWN)
            right[t] = sum(r["reward"] == 1.0 for r in rows["correct"].values())
        loop = sum(call_usd(c, prices["models"]) for c in calls)
        loop6 = sum(
            call_usd(c, prices["models"]) for c in calls if c["candidate"] in swap.TASKS
        )
        by_agent: dict[str, float] = {}
        for c in calls:
            by_agent[c["agent"]] = by_agent.get(c["agent"], 0) + call_usd(
                c, prices["models"]
            )
        lines[line] = {
            "models": dict(
                zip(("attack_judge_repair", "ablate_solve"), LINES[line], strict=True)
            ),
            "effort": config(line).agents.effort,
            "common_tasks_shipped": len(ok),
            "of": len(swap.TASKS),
            "other_drafts": {
                c: done[c].status if c in done else "not run"
                for c in ids
                if c not in swap.TASKS
            },
            "rejected": {
                c: f"{v.reject_gate}: {v.reject_reason}"
                for c, v in done.items()
                if v.status == "rejected"
            },
            "unseen_attacks": {
                "caught": sum(unseen.values()),
                "of": sum(n_unseen.values()),
                "by_task": {t: [unseen.get(t, 0), n_unseen[t]] for t in swap.TASKS},
            },
            "opus_attacks": {
                "caught": sum(shown.values()),
                "of": sum(n_shown.values()),
            },
            "correct_accepted": {
                "accepted": sum(right.values()),
                "of": base["repair"]["opus"]["correct_accepted"]["of"],
            },
            "calls": len(calls),
            "failed_calls": sum(not c["ok"] and LIMIT not in c["error"] for c in calls),
            "refused_by_usage_limit": sum(LIMIT in (c["error"] or "") for c in calls),
            "model_minutes": round(sum(c["seconds"] for c in calls) / 60),
            "loop_usd_all_calls": round(loop, 2),
            "loop_usd_six_tasks": round(loop6, 2),
            "loop_usd_by_agent": {k: round(v, 2) for k, v in sorted(by_agent.items())},
            "usd_per_shipped_task": round((loop6 + opus_drafts) / len(ok), 2)
            if ok
            else None,
        }
    ref = base["rounds"]["v3"]["unseen_attacks"]

    def fits(r: dict) -> bool:
        return (
            r["common_tasks_shipped"] >= 5
            and r["unseen_attacks"]["caught"] / r["unseen_attacks"]["of"]
            >= ref["rate"] - 0.05
            and r["correct_accepted"]["accepted"] >= r["correct_accepted"]["of"] - 1
        )

    good = [k for k, r in lines.items() if fits(r)]
    out = {
        "rule": "experiments/low_cost/RULE.md",
        "prices": {k: prices[k] for k in ("source", "read_on", "unit")},
        "cost_basis": "six common tasks: every call of the line on them, failed "
        "and repeated ones included, plus each task's own recorded Opus draft "
        f"(${opus_drafts:.2f} for six); list price, nothing billed",
        "opus_line": {
            "common_tasks_shipped": len(swap.TASKS),
            "unseen_attacks": ref,
            "correct_accepted": base["rounds"]["v3"]["correct_accepted"],
            "loop_usd_six_tasks": round(opus_loop, 2),
            "usd_per_shipped_task": round(
                (opus_loop + opus_drafts) / len(swap.TASKS), 2
            ),
            "usd_per_shipped_task_all_drafts": cost["usd_per_shipped_task"],
        },
        "lines": lines,
        "acceptable": good,
        "recommended": min(good, key=lambda k: lines[k]["usd_per_shipped_task"])
        if good
        else "opus",
    }
    (ROOT / "evidence/low_cost.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    command, *rest = sys.argv[1:]
    if command == "forge":
        forge(rest[0], rest[1:])
    elif command == "score":
        score(rest[0])
    elif command == "audit":
        audit()
    elif command == "summary":
        summary()
