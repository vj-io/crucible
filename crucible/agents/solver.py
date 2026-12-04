"""Blind solver: a second, independent solution from the instruction alone.

CLAUDE.md rule 6: the workdir holds the baseline checkout and
instruction.md (plus the test launcher) and sits in a temp dir outside the
repository, so neither the hidden tests, the reference patch, work/ nor the
ledger is within reach."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from crucible.agents import runner
from crucible.agents.workdir import HarvestError, prepare_checkout, source_diff
from crucible.config import Config
from crucible.models import Candidate
from crucible.workspace import Workspace

KIND = "solver"
NOTES = "AMBIGUITIES.md"


def harvest(adapter, cwd: Path) -> dict[str, str]:
    patch = source_diff(cwd, adapter.source_pathspecs())
    if not patch.strip():
        raise HarvestError("no change to the package source")
    files = {"solution.patch": patch}
    if (cwd / NOTES).is_file():
        files[NOTES] = (cwd / NOTES).read_text(encoding="utf-8")
    return files


def solve(
    adapter,
    cfg: Config,
    candidate: str,
    instruction: str,
    inputs: dict,
    *,
    agent: str = KIND,
    model: str | None = None,
    logs: Path | None = None,
) -> dict:
    """One blind solver call: the baseline checkout and instruction.md only.
    G5 and calibration both come through here; `inputs` keys the ledger."""
    prompt = runner.render(
        "solver",
        {
            "source_dirs": runner.source_text(adapter),
            "workdir_rules": runner.workdir_rules(False, adapter.prompts_dir),
        },
        adapter.prompts_dir,
    )
    return runner.invoke(
        agent,
        prompt,
        inputs,
        cfg=cfg,
        candidate=candidate,
        base=Path(tempfile.mkdtemp(prefix="crucible-solver-")),
        prepare=lambda cwd: prepare_checkout(
            adapter, cwd, files={"instruction.md": instruction}
        ),
        harvest=lambda cwd: harvest(adapter, cwd),
        tools=runner.EDIT_TOOLS,
        allowed=runner.edit_allowed(adapter),
        env_extra=adapter.host_env,
        logs=logs,
        model=model,
    )


def run(adapter, cfg: Config, ws: Workspace, cand: Candidate, attempt: int) -> dict:
    """Attempt `attempt` (1-based): writes <model>-<attempt>.patch, the
    manifest, meta.json and AMBIGUITIES.md into ws.attacks("solver")."""
    model = runner.model_for(cfg, "solver")
    instruction = ws.instruction.read_text()
    inputs = {
        "base_commit": adapter.base_commit,
        "instruction": instruction,
        "attempt": attempt,
    }
    rec = solve(
        adapter,
        cfg,
        cand.id,
        instruction,
        inputs,
        logs=ws.root / "agent_logs" / f"solver-{attempt}",
    )
    d = ws.attacks(KIND)
    d.mkdir(parents=True, exist_ok=True)
    stem = f"{model}-{attempt}"
    files = rec["output"]["files"]
    if rec["ok"] and "solution.patch" in files:
        (d / f"{stem}.patch").write_text(files["solution.patch"])
        manifest = _load(d / "manifest.json")
        manifest[stem] = {
            "violates": None,
            "description": f"blind solver, attempt {attempt} ({model})",
            "origin": KIND,
        }
        _dump(d / "manifest.json", manifest)
    meta = _load(d / "meta.json")
    meta[stem] = {
        "model": model,
        "model_resolved": rec.get("model_resolved"),
        "attempt": attempt,
        "ok": rec["ok"],
        "error": rec.get("error"),
        "ledger_key": rec["key"],
    }
    _dump(d / "meta.json", meta)
    if files.get(NOTES, "").strip():
        with open(d / NOTES, "a", encoding="utf-8") as f:
            f.write(f"## {stem}\n\n{files[NOTES].strip()}\n\n")
    return rec


def _load(p: Path) -> dict:
    return json.loads(p.read_text()) if p.exists() else {}


def _dump(p: Path, data: dict) -> None:
    p.write_text(json.dumps(data, indent=1) + "\n")
