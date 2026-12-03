"""Setter agent: fills a slot with requirements, instruction, reference
implementation and hidden tests. `harvest_task` and `install` are shared
with the repair agent, which edits the same files."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from crucible import ledger
from crucible.agents import runner
from crucible.agents.workdir import (
    HarvestError,
    new_test_files,
    prepare_checkout,
    read_out,
    source_diff,
    write_files,
)
from crucible.config import Config, Dirs, ledger_mode
from crucible.models import Requirement, Slot
from crucible.workspace import Workspace

REQUIREMENT_RANGE = {"small": "4 to 6", "medium": "7 to 9", "large": "10 to 12"}
KIND_MEANING = {
    "new-public-api": "a new public class, function or decorator; every"
    " existing test keeps passing",
    "extension": "a new parameter or mode on something that exists, off by"
    " default; every existing test keeps passing",
    "behaviour-change": "an existing, intended default changes; existing tests"
    " that assert the old behaviour are listed in `expected_changes`",
}
DEPTH_MEANING = {
    "isolated": "the feature stands alone",
    "paired": "it must cooperate with one existing feature (for example"
    " defaults or environment variables)",
    "cross-cutting": "it shows up in parsing, help output and error messages together",
}
TASK_FILES = ("requirements.json", "instruction.md", "meta.json")


def host_failures(adapter, dirs: Dirs) -> list[str]:
    """Upstream tests that already fail on this host at the baseline, so the
    setter does not chase them. Measured once and kept beside the ledger:
    the list is part of the setter prompt, so a replay must read the same
    list rather than measure its own machine."""
    path = (ledger.LEDGER_DIR or dirs.ledger) / "host" / f"{adapter.name}.json"
    if path.exists():
        return json.loads(path.read_text())["failures"]
    if ledger_mode() == "replay":
        return []
    with tempfile.TemporaryDirectory(prefix="crucible-host-") as tmp:
        checkout = adapter.checkout(Path(tmp) / "repo")
        junit = Path(tmp) / "junit.xml"
        subprocess.run(
            adapter.test_command(str(junit)),
            cwd=checkout,
            env=runner.agent_env(adapter.host_env(checkout)),
            capture_output=True,
            timeout=1800,
        )
        statuses = adapter.parse_results(str(junit))
    failures = sorted(t for t, s in statuses.items() if s in ("failed", "error"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "tests": len(statuses),
                "failures": failures,
            },
            indent=1,
        )
        + "\n"
    )
    return failures


def slot_text(adapter, slot: Slot) -> str:
    sub = {s.key: s for s in adapter.subsystems}.get(slot.subsystem)
    where = f" ({', '.join(f'`{p}`' for p in sub.paths)})" if sub else ""
    title = f"{sub.title}: {sub.touches}" if sub else slot.subsystem
    return "\n".join(
        [
            f"- Subsystem: `{slot.subsystem}`, {title}{where}",
            f"- Change kind: `{slot.change_kind}`, {KIND_MEANING[slot.change_kind]}",
            f"- Interaction depth: `{slot.depth}`, {DEPTH_MEANING[slot.depth]}",
            f"- Size: `{slot.size}`, {REQUIREMENT_RANGE[slot.size]} requirements",
            f"- Seed idea: {slot.idea or '(none: propose one)'}",
        ]
    )


def taken_text(taken: list[dict], slot: Slot) -> str:
    lines = [
        f"- {t['title']} (changes: {', '.join(t['changed_symbols']) or 'n/a'})"
        for t in taken
    ]
    if slot.avoid:
        lines.append(f"- Ideas planned for other slots: {', '.join(slot.avoid)}")
    return "\n".join(lines) or "- nothing yet"


def harvest_task(adapter, cwd: Path, test_name: str | None = None) -> dict[str, str]:
    """The task files an agent left in its checkout, keyed by their path
    under ws.setter. Raises HarvestError when one is missing or malformed."""
    out = read_out(cwd)
    missing = [f for f in TASK_FILES if f not in out]
    if missing:
        raise HarvestError(f"missing crucible_out/{', crucible_out/'.join(missing)}")
    reqs = json.loads(out["requirements.json"])
    if not isinstance(reqs, list) or not reqs:
        raise HarvestError("requirements.json is not a non-empty list")
    for r in reqs:
        Requirement.model_validate(r)
    meta = json.loads(out["meta.json"])
    if not isinstance(meta, dict) or not meta.get("slug") or not meta.get("title"):
        raise HarvestError("meta.json needs at least `title` and `slug`")
    patch = source_diff(cwd, adapter.source_pathspecs())
    if not patch.strip():
        raise HarvestError("no change to the package source")
    tests = new_test_files(adapter, cwd)
    if len(tests) != 1:
        raise HarvestError(f"expected one new feature test file, found {sorted(tests)}")
    name = test_name or adapter.feature_test_name(str(meta["slug"]))
    files = {f: out[f] for f in TASK_FILES}
    files["solution.patch"] = patch
    files[f"feature/{name}"] = next(iter(tests.values()))
    if "repairs.log" in out:
        files["repairs.log"] = out["repairs.log"]
    return files


def install(ws: Workspace, files: dict[str, str]) -> None:
    """Replace ws.setter with the harvested task files."""
    files = {k: v for k, v in files.items() if k != "repairs.log"}
    if ws.setter.exists():
        shutil.rmtree(ws.setter)
    write_files(ws.setter, files)


def run(
    adapter,
    cfg: Config,
    dirs: Dirs,
    slot: Slot,
    *,
    code_map: str,
    taken: list[dict],
    label: str,
) -> dict:
    """One setter call for `slot`. Returns the ledger record; its
    output.files are the task files for ws.setter."""
    ps = cfg.gates.patch_size
    fails = host_failures(adapter, dirs)
    placeholder = "slugplaceholder"
    values = {
        "slot": slot_text(adapter, slot),
        "code_map": code_map,
        "taken": taken_text(taken, slot),
        "min_added_lines": str(ps["min_added_lines"]),
        "max_added_lines": str(ps["max_added_lines"]),
        "requirement_range": REQUIREMENT_RANGE[slot.size],
        "source_dirs": runner.source_text(adapter),
        "host_failures": (
            "These existing tests already fail on this machine at the baseline;"
            f" ignore them: {', '.join(fails)}."
            if fails
            else "No existing test fails on this machine at the baseline."
        ),
        "test_dir": adapter.test_dir,
        "feature_test_example": adapter.feature_test_name(placeholder).replace(
            placeholder, "<slug>"
        ),
        "instruction_style": runner.prompt_text(
            "instruction_style", adapter.prompts_dir
        ),
        "app_dir": adapter.app_dir,
        "base_version": str(adapter.base_version),
        "container_source": ", ".join(
            f"`{adapter.app_dir}/{d}`" for d in adapter.source_dirs
        ),
        "container_test_command": adapter.container_test_command,
        "subsystem": slot.subsystem,
        "change_kind": slot.change_kind,
        "workdir_rules": runner.workdir_rules(False, adapter.prompts_dir),
    }
    prompt = runner.render("setter", values, adapter.prompts_dir)
    inputs = {
        "repo": adapter.name,
        "base_commit": adapter.base_commit,
        "slot": slot.model_dump(),
    }
    return runner.invoke(
        "setter",
        prompt,
        inputs,
        cfg=cfg,
        candidate=label,
        base=runner.AGENTS_CACHE / label / "setter-0",
        prepare=lambda cwd: prepare_checkout(adapter, cwd),
        harvest=lambda cwd: harvest_task(adapter, cwd),
        tools=runner.EDIT_TOOLS,
        allowed=runner.edit_allowed(adapter),
        env_extra=adapter.host_env,
        logs=dirs.work / "agent_logs" / f"{slot.id}-setter",
    )
