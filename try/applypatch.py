"""Apply a unified diff (git format) to files in a directory.

Pure standard library, so the same code runs on the host and in Pyodide.
Hunks must match exactly at their stated line, or within a small offset; a
hunk that matches nowhere raises PatchError, as `git apply` would refuse.
"""

from __future__ import annotations

import os
import re

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class PatchError(Exception):
    pass


def _strip(path: str) -> str | None:
    path = path.strip().split("\t")[0]
    if path == "/dev/null":
        return None
    return path[2:] if path[:2] in ("a/", "b/") else path


def parse(text: str) -> list[dict]:
    files: list[dict] = []
    lines = text.splitlines(keepends=True)
    i = 0
    cur = None
    while i < len(lines):
        line = lines[i]
        if line.startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
            cur = {"old": _strip(line[4:]), "new": _strip(lines[i + 1][4:]), "hunks": []}
            files.append(cur)
            i += 2
            continue
        m = HUNK.match(line)
        if m and cur is not None:
            old_start = int(m.group(1))
            body = []
            i += 1
            while i < len(lines) and not lines[i].startswith(("@@ ", "--- ", "diff --git")):
                ln = lines[i]
                if ln.startswith("\\"):  # "\ No newline at end of file"
                    if body:
                        body[-1] = (body[-1][0], body[-1][1].rstrip("\n"))
                elif ln[:1] in (" ", "+", "-"):
                    body.append((ln[0], ln[1:]))
                elif ln in ("\n", "\r\n"):  # blank context line with its space stripped
                    body.append((" ", "\n"))
                else:
                    break
                i += 1
            cur["hunks"].append({"start": old_start, "body": body})
            continue
        i += 1
    return files


def _apply_hunks(old: list[str], hunks: list[dict]) -> list[str]:
    out: list[str] = []
    pos = 0
    for h in hunks:
        src = [t for k, t in h["body"] if k in (" ", "-")]
        dst = [t for k, t in h["body"] if k in (" ", "+")]
        want = max(h["start"] - 1, 0) if src else h["start"]
        found = None
        for delta in range(0, 200):
            for cand in ((want + delta,) if delta == 0 else (want + delta, want - delta)):
                if cand < pos or cand + len(src) > len(old):
                    continue
                if old[cand : cand + len(src)] == src:
                    found = cand
                    break
            if found is not None:
                break
        if found is None:
            raise PatchError(f"hunk at line {h['start']} does not apply")
        out.extend(old[pos:found])
        out.extend(dst)
        pos = found + len(src)
    out.extend(old[pos:])
    return out


def apply(text: str, root: str, only_prefix: str = "", skipped: list | None = None) -> list[str]:
    """Apply `text` under `root`; return the paths changed. With only_prefix,
    changes to other paths are left out and listed in `skipped`."""
    changed = []
    for f in parse(text):
        target = f["new"] or f["old"]
        if target is None:
            continue
        if only_prefix and not target.startswith(only_prefix):
            if skipped is not None:
                skipped.append(target)
            continue
        path = os.path.join(root, target)
        if f["new"] is None:  # deletion
            if os.path.exists(os.path.join(root, f["old"])):
                os.remove(os.path.join(root, f["old"]))
            changed.append(f["old"])
            continue
        old = []
        if f["old"] is not None:
            src_path = os.path.join(root, f["old"])
            if not os.path.exists(src_path):
                raise PatchError(f"{f['old']}: no such file")
            with open(src_path, encoding="utf-8", newline="") as fh:
                old = fh.read().splitlines(keepends=True)
        new = _apply_hunks(old, f["hunks"])
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write("".join(new))
        if f["old"] is not None and f["old"] != f["new"]:
            os.remove(os.path.join(root, f["old"]))
        changed.append(target)
    if not changed and not (skipped):
        raise PatchError("no file changes found in the patch")
    return changed
