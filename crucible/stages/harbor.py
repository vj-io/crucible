"""F14, G17, G18: the official Harbor commands on packaged tasks.

For each task: `harbor lint` with the default rules and with `--select
ALL`, then `harbor run -a nop` and `-a oracle`, `runs` times each. A
compact record of every trial goes to evidence/<task>/harbor/, with
summary.json holding the rewards and both gate results.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from crucible.config import Dirs, rel_to_root
from crucible.gates.harbor_matrix import lint_gate, matrix_gate
from crucible.models import GateResult
from crucible.verifier import write_lf

TASKS_AT_ONCE = 2
RUN_TIMEOUT = 3600  # build 900 + agent 1800 + verifier 600, with slack
PHASES = ("environment_setup", "agent_setup", "agent_execution", "verifier")


def harbor_bin() -> str:
    return str(Path(sys.executable).parent / "harbor")


def lint(task_dir: Path) -> dict:
    out = {}
    for key, extra in (("default", []), ("all", ["--select", "ALL"])):
        r = subprocess.run(
            [harbor_bin(), "lint", "--json", *extra, str(task_dir)],
            capture_output=True,
            text=True,
        )
        try:
            findings = json.loads(r.stdout)
        except ValueError:
            findings = [{"rule": "unreadable-lint-output", "message": r.stderr[-500:]}]
        out[key] = {"exit": r.returncode, "findings": findings}
    return out


def _seconds(span: dict | None) -> float | None:
    if not span or not span.get("started_at") or not span.get("finished_at"):
        return None
    t0 = datetime.fromisoformat(span["started_at"])
    t1 = datetime.fromisoformat(span["finished_at"])
    return round((t1 - t0).total_seconds(), 2)


def parse_job(job_dir: Path) -> dict:
    """Reward, grade.json and log ends of the single trial in a job dir."""
    trials = sorted(p for p in job_dir.glob("*/*/result.json"))
    if len(trials) != 1:
        return {"reward": None, "regression_ok": None, "error": f"{len(trials)} trials"}
    trial = trials[0].parent
    res = json.loads(trials[0].read_text())
    rewards = (res.get("verifier_result") or {}).get("rewards") or {}
    vdir = trial / "verifier"
    grade_file = vdir / "grade.json"
    grade = json.loads(grade_file.read_text()) if grade_file.exists() else None
    logs = {}
    for log in sorted(vdir.glob("*.log")):
        lines = log.read_text(errors="replace").splitlines()
        logs[log.name] = {"head": lines[:5], "tail": lines[-5:]}
    return {
        "reward": rewards.get("reward"),
        "regression_ok": (grade or {}).get("regression_ok"),
        "grade": grade,
        "logs": logs,
        "exception": res.get("exception_info"),
        "seconds": {
            "total": _seconds(res),
            **{p: _seconds(res.get(p)) for p in PHASES},
        },
        "trial": rel_to_root(trial),
    }


def run_trial(task_dir: Path, agent: str, out: Path) -> dict:
    """One official `harbor run` into a fresh job dir `out`."""
    if out.exists():
        shutil.rmtree(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [harbor_bin(), "run", "-p", str(task_dir), "-a", agent, "-k", "1"]
    cmd += ["-o", str(out), "--no-delete", "-y"]
    start = time.monotonic()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=RUN_TIMEOUT)
        exit_code, log = r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired as e:
        exit_code, log = None, f"timed out after {RUN_TIMEOUT}s\n{e.stdout or ''}"
    write_lf(out.parent / f"{out.name}.log", log)
    rec = parse_job(out)
    rec.update(
        agent=agent, exit=exit_code, wall_seconds=round(time.monotonic() - start, 2)
    )
    return rec


def _one_task(dirs: Dirs, task_id: str, runs: int) -> list[GateResult]:
    task_dir = dirs.tasks / task_id
    ev = dirs.evidence / task_id / "harbor"
    ev.mkdir(parents=True, exist_ok=True)
    summary_path = str(ev / "summary.json")
    findings = lint(task_dir)
    records: dict[str, list[dict]] = {"nop": [], "oracle": []}
    for agent in records:
        for i in range(1, runs + 1):
            rec = run_trial(task_dir, agent, dirs.jobs / task_id / f"{agent}-{i}")
            write_lf(ev / f"{agent}-{i}.json", json.dumps(rec, indent=1) + "\n")
            records[agent].append(rec)
    gates = [
        lint_gate(findings, summary_path),
        matrix_gate(records["nop"], records["oracle"], runs, summary_path),
    ]
    summary = {
        "task": task_id,
        "lint": {
            "passed": gates[0].passed,
            "findings": findings["all"]["findings"],  # ALL includes the defaults
            **findings,
        },
        **{
            agent: [
                {k: r.get(k) for k in ("reward", "regression_ok", "exit", "seconds")}
                for r in recs
            ]
            for agent, recs in records.items()
        },
        "runs": runs,
        "gates": [g.model_dump() for g in gates],
    }
    write_lf(ev / "summary.json", json.dumps(summary, indent=1) + "\n")
    return gates


def run(
    dirs: Dirs, task_ids: list[str] | None = None, runs: int = 3
) -> dict[str, list[GateResult]]:
    """[G17 lint, G18 matrix] per task; at most two tasks at once."""
    if task_ids is None:
        task_ids = sorted(p.parent.name for p in dirs.tasks.glob("*/task.toml"))
    with ThreadPoolExecutor(max_workers=TASKS_AT_ONCE) as pool:
        gates = pool.map(lambda t: _one_task(dirs, t, runs), task_ids)
        return dict(zip(task_ids, gates, strict=True))


def score_patch_in_harbor(task_dir: Path, patch_text: str, label: str) -> float | None:
    """Harbor-grounded score for any patch: a copy of the task with the patch
    as its solution, run once by the oracle agent."""
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", label)
    jobs = Dirs().jobs / task_dir.name
    jobs.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="score-", dir=jobs) as tmp:
        copy = Path(tmp) / task_dir.name
        shutil.copytree(task_dir, copy)
        write_lf(copy / "solution" / "solution.patch", patch_text)
        return run_trial(copy, "oracle", jobs / f"score-{safe}")["reward"]
