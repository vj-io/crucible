"""Repair agent: given the failing gates, edits the tests, instruction and
requirements (or the reference, for a regression), and the result replaces
ws.setter. One line per round goes to ws.repairs_log and cand.repairs."""

from __future__ import annotations

from crucible.agents import runner
from crucible.agents.setter import harvest_task, install
from crucible.agents.workdir import OUT, prepare_checkout
from crucible.config import Config
from crucible.models import Candidate
from crucible.workspace import Workspace


def run(
    adapter,
    cfg: Config,
    ws: Workspace,
    cand: Candidate,
    rnd: int,
    gates: list[str],
    failure: str,
    spec_only: bool = False,
) -> dict:
    """`failure` is the rendered gate output (paths and timings removed).
    `spec_only`: the tests and reference are final, so only the instruction
    and requirements are taken from the agent's output."""
    task = {
        "requirements.json": ws.requirements_file.read_text(),
        "instruction.md": ws.instruction.read_text(),
        "meta.json": ws.meta_file.read_text(),
    }
    patch = ws.solution.read_text()
    tests = ws.feature_tests()
    prompt = runner.render(
        "repair",
        {
            "round": str(rnd),
            "failure": failure,
            "test_dir": adapter.test_dir,
            "feature_test_file": cand.feature_test_file,
            "source_dirs": runner.source_text(adapter),
            "workdir_rules": runner.workdir_rules(False, adapter.prompts_dir),
        },
        adapter.prompts_dir,
    )
    inputs = {
        "base_commit": adapter.base_commit,
        "round": rnd,
        "task": task,
        "solution": patch,
        "tests": tests,
    }
    rec = runner.invoke(
        "repair",
        prompt,
        inputs,
        cfg=cfg,
        candidate=cand.id,
        base=runner.AGENTS_CACHE / cand.id / f"repair-{rnd}",
        prepare=lambda cwd: prepare_checkout(
            adapter,
            cwd,
            patch=patch,
            tests=tests,
            files={f"{OUT}/{k}": v for k, v in task.items()},
        ),
        harvest=lambda cwd: harvest_task(adapter, cwd, cand.feature_test_file),
        tools=runner.EDIT_TOOLS,
        allowed=runner.edit_allowed(adapter),
        env_extra=adapter.host_env,
        logs=ws.root / "agent_logs" / f"repair-{rnd}",
    )
    files = rec["output"]["files"]
    if rec["ok"]:
        lines = [ln for ln in files.get("repairs.log", "").splitlines() if ln.strip()]
        change = lines[-1].strip() if lines else "(no repairs.log line)"
        if spec_only:
            ws.instruction.write_text(files["instruction.md"])
            ws.requirements_file.write_text(files["requirements.json"])
        else:
            install(ws, files)
    else:
        change = f"repair agent failed: {rec.get('error')}"
    with open(ws.repairs_log, "a", encoding="utf-8") as f:
        f.write(f"round {rnd} [{', '.join(gates)}]: {change}\n")
    cand.repairs.append({"round": str(rnd), "gate": ", ".join(gates), "change": change})
    return rec
