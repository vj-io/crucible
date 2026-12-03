"""Ablator agent: one patch per requirement, each the reference with exactly
that requirement's behaviour removed. Writes ws.attacks("ablation")."""

from __future__ import annotations

import shutil

from crucible.agents import runner
from crucible.agents.workdir import OUT, prepare_checkout, read_out, write_files
from crucible.config import Config
from crucible.models import Candidate
from crucible.workspace import Workspace

KIND = "ablation"


def harvest(cwd) -> dict[str, str]:
    prefix = f"{KIND}/"
    return {
        k[len(prefix) :]: v for k, v in read_out(cwd).items() if k.startswith(prefix)
    }


def run(adapter, cfg: Config, ws: Workspace, cand: Candidate, rnd: int) -> dict:
    reqs = ws.requirements()
    patch = ws.solution.read_text()
    instruction = ws.instruction.read_text()
    prompt = runner.render(
        "ablator",
        {
            "requirements": runner.requirements_text(reqs),
            "source_dirs": runner.source_text(adapter),
            "workdir_rules": runner.workdir_rules(True, adapter.prompts_dir),
        },
        adapter.prompts_dir,
    )
    # The hidden tests are not in the workdir, so they are not an input:
    # a repair that only adds tests reuses this call from the ledger.
    inputs = {
        "base_commit": adapter.base_commit,
        "solution": patch,
        "instruction": instruction,
    }
    rec = runner.invoke(
        "ablator",
        prompt,
        inputs,
        cfg=cfg,
        candidate=cand.id,
        base=runner.AGENTS_CACHE / cand.id / f"ablator-{rnd}",
        prepare=lambda cwd: prepare_checkout(
            adapter,
            cwd,
            patch=patch,
            files={f"{OUT}/instruction.md": instruction},
            save_kind=KIND,
        ),
        harvest=harvest,
        tools=runner.EDIT_TOOLS,
        allowed=runner.edit_allowed(adapter, save_helpers=True),
        env_extra=adapter.host_env,
        logs=ws.root / "agent_logs" / f"ablator-{rnd}",
    )
    d = ws.attacks(KIND)
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    write_files(d, rec["output"]["files"])  # a timed-out run keeps what it saved
    return rec
