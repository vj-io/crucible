"""Helpers shared by the gates: patch parsing, git searches in the adapter's
clone, and scoring a directory of attack patches through the sandbox."""

from __future__ import annotations

import json
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from crucible.models import GateResult, ScenarioResult
from crucible.sandbox import Scenario, run_many
from crucible.workspace import Workspace

# Docker is shared by four workers on one VM (briefs/00-common.md).
WORKERS = 4

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")


@dataclass
class Hunk:
    context: str  # git's "function context" after the second @@
    lines: list[tuple[str, int, str]] = field(
        default_factory=list
    )  # (' '|'+', new line, text)


@dataclass
class FileDiff:
    path: str  # new path, or the old one for a deletion
    hunks: list[Hunk] = field(default_factory=list)

    def added(self) -> list[tuple[int, str]]:
        return [(n, t) for h in self.hunks for k, n, t in h.lines if k == "+"]


def parse_patch(patch: str) -> list[FileDiff]:
    """Unified diff -> files with their hunks. Counts the lines each hunk
    declares, so a removed line that happens to start with `-- ` is not
    mistaken for a file header."""
    files: list[FileDiff] = []
    old_path = ""
    cur: FileDiff | None = None
    hunk: Hunk | None = None
    old_left = new_left = 0
    new_no = 0
    for line in patch.splitlines():
        if old_left > 0 or new_left > 0:
            c = line[:1]
            if c == "\\":
                continue
            if c == "-":
                old_left -= 1
            elif c == "+":
                new_left -= 1
                hunk.lines.append(("+", new_no, line[1:]))
                new_no += 1
            else:
                old_left -= 1
                new_left -= 1
                hunk.lines.append((" ", new_no, line[1:]))
                new_no += 1
            continue
        if line.startswith("--- "):
            old_path = line[4:].split("\t")[0]
        elif line.startswith("+++ "):
            new = line[4:].split("\t")[0]
            name = old_path if new == "/dev/null" else new
            cur = FileDiff(re.sub(r"^[ab]/", "", name))
            files.append(cur)
        elif (m := _HUNK.match(line)) and cur is not None:
            old_left = int(m.group(2) or 1)
            new_left = int(m.group(4) or 1)
            new_no = int(m.group(3))
            hunk = Hunk(m.group(5).strip())
            cur.hunks.append(hunk)
    return files


def added_lines(patch: str) -> list[tuple[str, int, str]]:
    """(path, line number in the patched file, text) of every added line."""
    return [(f.path, n, t) for f in parse_patch(patch) for n, t in f.added()]


def under(path: str, pathspecs: list[str]) -> bool:
    return any(
        path == p.rstrip("/") or path.startswith(p.rstrip("/") + "/") for p in pathspecs
    )


# --- git searches in the adapter's clone -------------------------------------


def ere(probe: str) -> str:
    """Make a probe usable with `git grep -E` on any platform: BSD regex has no
    `\\b`, so a leading or trailing one becomes an explicit boundary class."""
    if probe.startswith("\\b"):
        probe = "(^|[^A-Za-z0-9_])" + probe[2:]
    if probe.endswith("\\b"):
        probe = probe[:-2] + "($|[^A-Za-z0-9_])"
    return probe


def git_grep(
    adapter, ref: str, pattern: str, pathspecs: list[str], only: bool = False
) -> list[str]:
    """`file:line:text` hits (`text` only with only=True) of an ERE at `ref`."""
    flags = "-hoE" if only else "-nIE"
    r = subprocess.run(
        [
            "git",
            "-C",
            str(adapter.clone),
            "grep",
            flags,
            "-e",
            pattern,
            ref,
            "--",
            *pathspecs,
        ],
        capture_output=True,
        text=True,
    )
    if r.returncode > 1:
        raise RuntimeError(f"git grep failed for {pattern!r}: {r.stderr.strip()[:200]}")
    prefix = f"{ref}:"
    return [ln.removeprefix(prefix) for ln in r.stdout.splitlines() if ln]


def source_files(adapter, ref: str | None = None) -> list[str]:
    """Every file under the adapter's source dirs at `ref` (default: the baseline)."""
    r = subprocess.run(
        [
            "git",
            "-C",
            str(adapter.clone),
            "ls-tree",
            "-r",
            "--name-only",
            ref or adapter.base_commit,
            "--",
            *adapter.source_pathspecs(),
        ],
        capture_output=True,
        text=True,
    )
    return r.stdout.split()


_DEF = (
    r"^[[:space:]]*(async[[:space:]]+def|def|class)[[:space:]]+[A-Za-z_][A-Za-z0-9_]*"
)
_ASSIGN = r"^[A-Za-z_][A-Za-z0-9_]*[[:space:]]*(:[^=]*)?="


def defined_names(adapter, ref: str) -> set[str]:
    """Names the source defines at `ref` (def, class, module-level assignment)."""
    names: set[str] = set()
    for pat in (_DEF, _ASSIGN):
        for text in git_grep(adapter, ref, pat, adapter.source_pathspecs(), only=True):
            if m := re.search(r"(?:def|class)\s+(\w+)", text) or re.match(
                r"(\w+)", text
            ):
                names.add(m.group(1))
    return names


# --- scoring attack patches ---------------------------------------------------


@dataclass
class Row:
    name: str  # patch stem
    meta: dict  # manifest entry
    result: ScenarioResult

    @property
    def reward(self) -> float | None:
        return self.result.reward


def load_manifest(directory: Path) -> dict[str, dict]:
    f = directory / "manifest.json"
    return json.loads(f.read_text()) if f.exists() else {}


def score_patches(
    adapter, ws: Workspace, kind: str, workers: int = WORKERS
) -> list[Row]:
    """Score every *.patch of ws.attacks(kind) with the task's own verifier."""
    d = ws.attacks(kind)
    manifest = load_manifest(d)
    patches = sorted(d.glob("*.patch"))
    scenarios = [
        Scenario(f"{kind}:{p.stem}", p.read_text(), patch_name=p.name) for p in patches
    ]
    results = (
        run_many(adapter, ws.tests, scenarios, workers=workers) if scenarios else []
    )
    return [
        Row(p.stem, manifest.get(p.stem, {}), r)
        for p, r in zip(patches, results, strict=True)
    ]


def caught_by_tag(result: ScenarioResult, tag: str | None) -> bool:
    """The rule of tools/local_gate.py: a patch that violates R5 counts as caught
    only if a test named test_r5_* fails; unrelated failures do not count."""
    return bool(tag) and any(f"::test_{tag.lower()}_" in t for t in result.f2p_failed)


def row_dict(row: Row) -> dict:
    r = row.result
    return {
        "name": row.name,
        "violates": row.meta.get("violates"),
        "description": row.meta.get("description", ""),
        "reward": r.reward,
        "applied": r.applied,
        "timed_out": r.timed_out,
        "f2p_failed": r.f2p_failed,
        "p2p_failed_count": r.p2p_failed_count,
        "reason": r.reason,
    }


def timed(gate: GateResult, start: float) -> GateResult:
    gate.seconds = round(time.monotonic() - start, 2)
    return gate
