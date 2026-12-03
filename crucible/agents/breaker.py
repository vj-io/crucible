"""Breaker agent: wrong-but-plausible patches, each tagged with the
requirement it violates. Adds to ws.attacks("breaker"); earlier rounds'
patches stay, so the repaired tests are checked against them too."""

from __future__ import annotations

import json

from crucible.agents import runner
from crucible.agents.workdir import OUT, prepare_checkout, read_out
from crucible.config import Config
from crucible.models import Candidate
from crucible.workspace import Workspace

KIND = "breaker"
MIN_NEW = 10


def known_text(manifest: dict) -> str:
    return (
        "\n".join(
            f"- `{name}` (violates {m.get('violates')}): {m.get('description', '')}"
            for name, m in sorted(manifest.items())
        )
        or "- none yet"
    )


def harvest(cwd) -> dict[str, str]:
    prefix = f"{KIND}/"
    return {
        k[len(prefix) :]: v for k, v in read_out(cwd).items() if k.startswith(prefix)
    }


def merge(dest, files: dict[str, str], rnd: int) -> list[str]:
    """Add harvested patches to `dest` without overwriting earlier ones; a
    name already taken gets a round suffix. Returns the stems written."""
    dest.mkdir(parents=True, exist_ok=True)
    mf = dest / "manifest.json"
    manifest = json.loads(mf.read_text()) if mf.exists() else {}
    try:
        new_manifest = json.loads(files.get("manifest.json", "{}"))
    except json.JSONDecodeError:
        new_manifest = {}
    written = []
    for rel, text in sorted(files.items()):
        if not rel.endswith(".patch") or "/" in rel:
            continue
        stem = name = rel[: -len(".patch")]
        n = 1
        while (dest / f"{name}.patch").exists():
            name = f"{stem}-r{rnd}" if n == 1 else f"{stem}-r{rnd}-{n}"
            n += 1
        (dest / f"{name}.patch").write_text(text)
        entry = dict(new_manifest.get(stem) or {})
        entry.setdefault("violates", None)
        entry.setdefault("description", "")
        entry["origin"] = KIND
        manifest[name] = entry
        written.append(name)
    mf.write_text(json.dumps(manifest, indent=1) + "\n")
    return written


def run(adapter, cfg: Config, ws: Workspace, cand: Candidate, rnd: int) -> dict:
    d = ws.attacks(KIND)
    mf = d / "manifest.json"
    known = json.loads(mf.read_text()) if mf.exists() else {}
    patch = ws.solution.read_text()
    instruction = ws.instruction.read_text()
    tests = ws.feature_tests()
    reqs = ws.requirements()
    prompt = runner.render(
        "breaker",
        {
            "requirements": runner.requirements_text(reqs),
            "known": known_text(known),
            "min_patches": str(max(MIN_NEW, cfg.gates.breaker["min_patches"])),
            "test_dir": adapter.test_dir,
            "feature_test_file": cand.feature_test_file,
            "source_dirs": runner.source_text(adapter),
            "workdir_rules": runner.workdir_rules(True, adapter.prompts_dir),
        },
        adapter.prompts_dir,
    )
    inputs = {
        "base_commit": adapter.base_commit,
        "solution": patch,
        "instruction": instruction,
        "tests": tests,
        "known": known,
    }
    rec = runner.invoke(
        "breaker",
        prompt,
        inputs,
        cfg=cfg,
        candidate=cand.id,
        base=runner.AGENTS_CACHE / cand.id / f"breaker-{rnd}",
        prepare=lambda cwd: prepare_checkout(
            adapter,
            cwd,
            patch=patch,
            tests=tests,
            files={f"{OUT}/instruction.md": instruction},
            save_kind=KIND,
        ),
        harvest=harvest,
        tools=runner.EDIT_TOOLS,
        allowed=runner.edit_allowed(adapter, save_helpers=True),
        env_extra=adapter.host_env,
        logs=ws.root / "agent_logs" / f"breaker-{rnd}",
    )
    merge(d, rec["output"]["files"], rnd)
    return rec
