"""Helpers shared by the gates: patch parsing, git searches in the adapter's
clone, and scoring a directory of attack patches through the sandbox."""

from __future__ import annotations

import fnmatch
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


# --- git pathspecs -------------------------------------------------------------
# An adapter's pathspecs may use git's pathspec magic (zod leaves its test files
# out of the source with ":(exclude,glob)..."). git commands apply it; the few
# places that read a pathspec themselves go through these helpers, which know
# `:(exclude)`, `:!`, `:^` and `:(glob)`. ponytail: other magic words (icase,
# attr, top) are not read here; add them when an adapter uses one.

_MAGIC = re.compile(r"^:\(([^)]*)\)(.*)$")


def _parse_spec(spec: str) -> tuple[set[str], str]:
    """(magic words, pattern) of one pathspec."""
    if m := _MAGIC.match(spec):
        return {w.strip() for w in m.group(1).split(",")}, m.group(2)
    if spec[:2] in (":!", ":^"):
        return {"exclude"}, spec[2:]
    return set(), spec


def _glob_regex(pattern: str) -> str:
    """git's `glob` magic as a regex: `*`, `?` and `[...]` stay inside one
    directory; `**/` spans zero or more directories, a final `/**` everything
    below."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i) and (i == 0 or pattern[i - 1] == "/"):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("/**", i) and i + 3 == len(pattern):
            out.append("/.*")
            i += 3
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        elif pattern[i] == "[" and (end := pattern.find("]", i + 2)) != -1:
            body = pattern[i + 1 : end]
            out.append("[" + ("^" + body[1:] if body[0] in "!^" else body) + "]")
            i = end + 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return "".join(out)


def _spec_matches(magic: set[str], pattern: str, path: str) -> bool:
    """git's rule: a pattern without wildcards matches the path and everything
    below it; a wildcard pattern must match the whole path."""
    if not re.search(r"[*?[]", pattern):
        p = pattern.rstrip("/")
        return path == p or path.startswith(p + "/")
    if "glob" in magic:
        return re.fullmatch(_glob_regex(pattern), path) is not None
    return fnmatch.fnmatchcase(path, pattern)


def under(path: str, pathspecs: list[str]) -> bool:
    """True when git would count `path` as matched by `pathspecs`: an include
    matches it and no exclusion does."""
    specs = [_parse_spec(s) for s in pathspecs]
    return any(
        _spec_matches(m, p, path) for m, p in specs if "exclude" not in m
    ) and not any(_spec_matches(m, p, path) for m, p in specs if "exclude" in m)


def included_paths(pathspecs: list[str]) -> list[str]:
    """The include patterns of `pathspecs` without their magic: what a prompt
    names as the source."""
    return [p for m, p in map(_parse_spec, pathspecs) if "exclude" not in m]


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
    """Every file the adapter's source pathspecs match at `ref` (default: the
    baseline). A diff from the empty tree lists them because `git ls-tree`
    rejects pathspec magic."""
    clone = str(adapter.clone)
    empty = subprocess.run(
        ["git", "-C", clone, "hash-object", "-t", "tree", "--stdin"],
        input="",
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    r = subprocess.run(
        [
            "git",
            "-C",
            clone,
            "diff-tree",
            "-r",
            "--name-only",
            "-z",
            empty,
            ref or adapter.base_commit,
            "--",
            *adapter.source_pathspecs(),
        ],
        capture_output=True,
        text=True,
    )
    if r.returncode:
        raise RuntimeError(f"listing the source failed: {r.stderr.strip()[:200]}")
    return [p for p in r.stdout.split("\0") if p]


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


def caught_by_tag(adapter, result: ScenarioResult, tag: str | None) -> bool:
    """The rule of tools/local_gate.py: a patch that violates R5 counts as caught
    only if a test named test_r5_* fails; unrelated failures do not count."""
    return bool(tag) and any(adapter.tagged_for(t, tag) for t in result.f2p_failed)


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
