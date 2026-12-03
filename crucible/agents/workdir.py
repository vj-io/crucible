"""Agent working directories: a baseline git checkout, helper scripts, and
harvesting what the agent changed.

Every editing agent works in a checkout made by `adapter.git_checkout()`, so
`git diff HEAD -- <source pathspecs>` (after `git add -A` of those paths)
is a patch against the baseline that includes new files. Outputs other
than source changes go to `crucible_out/`.
"""

from __future__ import annotations

import fnmatch
import shlex
import subprocess
import sys
from pathlib import Path

OUT = "crucible_out"
REFERENCE = ".crucible/reference.patch"
TEST_HELPER = "crucible-test"
SAVE_HELPER = "crucible-save"
RESET_HELPER = "crucible-reset"


class HarvestError(RuntimeError):
    """The agent finished but did not leave the outputs its prompt asks for."""


def git(cwd: Path, *args: str, stdin: str | None = None) -> str:
    if not (cwd / ".git").is_dir():
        # Never let a git command fall through to an enclosing repository.
        raise RuntimeError(f"{cwd} is not an agent checkout")
    r = subprocess.run(
        ["git", "-c", "core.quotepath=off", *args],
        cwd=cwd,
        input=stdin,
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr[-500:]}")
    return r.stdout


def apply_patch(cwd: Path, patch: str) -> None:
    if patch.strip():
        git(cwd, "apply", "--whitespace=nowarn", "-", stdin=patch)


def source_diff(cwd: Path, pathspecs: list[str]) -> str:
    git(cwd, "add", "-A", "--", *pathspecs)
    return git(cwd, "diff", "--no-color", "--no-ext-diff", "HEAD", "--", *pathspecs)


def new_test_files(adapter, cwd: Path) -> dict[str, str]:
    """Untracked files under the test dir that match the feature-test glob."""
    pattern = adapter.feature_test_glob
    out = git(
        cwd, "status", "--porcelain", "--untracked-files=all", "--", adapter.test_dir
    )
    found = {}
    for line in out.splitlines():
        if line.startswith("?? "):
            rel = line[3:].strip()
            if fnmatch.fnmatch(Path(rel).name, pattern):
                found[Path(rel).name] = (cwd / rel).read_text(encoding="utf-8")
    return found


def read_out(cwd: Path) -> dict[str, str]:
    root = cwd / OUT
    if not root.is_dir():
        return {}
    return {
        p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def write_files(dest: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


_AT_RUN = "/@CHECKOUT@"  # stands for the checkout path, known only when the script runs


def _sh_value(value: str) -> str:
    return '"$ROOT"'.join(shlex.quote(part) for part in value.split(_AT_RUN))


def _test_helper(adapter) -> str:
    # Values and argv words may name the checkout: _AT_RUN becomes "$ROOT".
    at_run = Path(_AT_RUN)
    env = adapter.host_env(at_run)
    exports = "".join(f"export {k}={_sh_value(v)}\n" for k, v in env.items())
    argv = " ".join(
        _sh_value(a) for a in adapter.host_test_argv(sys.executable, at_run)
    )
    return f"""#!/bin/sh
# ./crucible-test [tests and options]: run tests against this checkout.
# ./crucible-test --baseline <test files> [options]: run the given test files
# against an untouched copy of the baseline commit.
cd "$(dirname "$0")" || exit 1
ROOT="$PWD"
BASE=""
if [ "${{1:-}}" = "--baseline" ]; then
  shift
  BASE="$(mktemp -d)" || exit 1
  git archive HEAD | tar -x -C "$BASE" || exit 1
  for f in "$@"; do
    p="${{f%%::*}}"
    case "$p" in
      -*) ;;
      *) if [ -f "$p" ]; then mkdir -p "$BASE/$(dirname "$p")" && cp "$p" "$BASE/$p"; fi ;;
    esac
  done
  ROOT="$BASE"
  cd "$ROOT" || exit 1
fi
{exports}{argv} "$@"
status=$?
if [ -n "$BASE" ]; then rm -rf "$BASE"; fi
exit $status
"""


_SAVE = '''#!/usr/bin/env python3
"""./crucible-save <name> <violates> <description...> saves the current source
change as one {kind} patch and restores the reference implementation.
./crucible-reset restores the reference implementation."""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KIND = {kind!r}
SPECS = {specs!r}
REFERENCE = ROOT / {reference!r}


def git(*args):
    if not (ROOT / ".git").is_dir():
        sys.exit("not an agent checkout")
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        sys.exit("git " + " ".join(args) + " failed: " + r.stderr[-400:])
    return r.stdout


def reset():
    git("reset", "-q", "HEAD", "--", *SPECS)
    git("checkout", "--", *SPECS)
    git("clean", "-fdq", "--", *SPECS)
    if REFERENCE.exists() and REFERENCE.read_text().strip():
        git("apply", "--whitespace=nowarn", str(REFERENCE))


def save(args):
    if len(args) < 3:
        sys.exit("usage: ./crucible-save <name> <violates> <description...>")
    name, violates, desc = args[0], args[1], " ".join(args[2:])
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{{0,63}}", name):
        sys.exit("name: letters, digits, '_', '.' and '-' only, at most 64")
    git("add", "-A", "--", *SPECS)
    diff = git("diff", "--no-color", "--no-ext-diff", "HEAD", "--", *SPECS)
    ref = REFERENCE.read_text() if REFERENCE.exists() else ""
    if not diff.strip() or diff == ref:
        sys.exit("nothing to save: the source is the reference; make the change first")
    out = ROOT / "crucible_out" / KIND
    out.mkdir(parents=True, exist_ok=True)
    (out / (name + ".patch")).write_text(diff)
    mf = out / "manifest.json"
    manifest = json.loads(mf.read_text()) if mf.exists() else {{}}
    manifest[name] = {{
        "violates": None if violates.lower() in ("none", "null", "-") else violates,
        "description": desc,
        "origin": KIND,
    }}
    mf.write_text(json.dumps(manifest, indent=1) + "\\n")
    reset()
    print("saved crucible_out/" + KIND + "/" + name + ".patch; source restored")


if __name__ == "__main__":
    if Path(sys.argv[0]).name == "crucible-reset":
        reset()
        print("source restored to the reference implementation")
    else:
        save(sys.argv[1:])
'''


def prepare_checkout(
    adapter,
    cwd: Path,
    *,
    patch: str = "",
    tests: dict[str, str] | None = None,
    files: dict[str, str] | None = None,
    save_kind: str | None = None,
) -> Path:
    """Baseline checkout at `cwd` with `patch` applied (left uncommitted),
    hidden `tests` in the test dir, extra `files` (relative to `cwd`), the
    test helper, and, when `save_kind` is set, ./crucible-save and
    ./crucible-reset with `patch` as the reference they restore."""
    adapter.git_checkout(cwd)
    apply_patch(cwd, patch)
    write_files(cwd / adapter.test_dir, tests or {})
    write_files(cwd, files or {})
    helpers = {TEST_HELPER: _test_helper(adapter)}
    if save_kind:
        write_files(cwd, {REFERENCE: patch})
        script = _SAVE.format(
            kind=save_kind, specs=adapter.source_pathspecs(), reference=REFERENCE
        )
        helpers |= {SAVE_HELPER: script, RESET_HELPER: script}
    for name, text in helpers.items():
        (cwd / name).write_text(text)
        (cwd / name).chmod(0o755)
    return cwd
