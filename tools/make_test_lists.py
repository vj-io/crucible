#!/usr/bin/env python3
"""Derive SWE-bench-style test lists for a Crucible task, in the Docker sandbox.

Runs the whole suite (upstream tests + the task's hidden feature tests +
canary) on the baseline and on baseline+solution, `--runs` times each, and
writes into <task>/tests/:

  fail_to_pass.json  failed on every baseline run AND passed on every
                     solution run
  pass_to_pass.json  passed on every baseline run AND on every solution run
                     (tests that flake at the baseline are left out and
                     reported)
  canary.json        the tests in the canary file (they fail on purpose)

The canary file is rewritten too, in the current canary scheme (the nonce
stays), so the file and canary.json always agree.

It refuses to write lists when the task is malformed (gates G1-G3 of
crucible.stages.lists):
  * a feature test passes, errors or is skipped on the baseline
  * a feature test fails with the solution
  * an upstream test passes on the baseline but fails with the solution
  * a test's status differs between solution runs

Requirements: Docker. --repo and --python are accepted for compatibility
with the host-run version and ignored.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from local_gate import adapter_for  # noqa: E402

from crucible.models import Candidate, Slot  # noqa: E402
from crucible.stages.lists import derive_lists  # noqa: E402
from crucible.verifier import canary_file_name  # noqa: E402

LEGACY = "test_zz_canary_*.py"
from crucible.workspace import Workspace  # noqa: E402

LISTS = ("fail_to_pass", "pass_to_pass", "canary")


def _find_canary(adapter, tests: Path) -> tuple[Path, str]:
    """(canary file, nonce): the file canary.json names, else the one file
    of the first scheme, whose name carried the nonce."""
    listed = tests / "canary.json"
    ids = json.loads(listed.read_text()) if listed.exists() else []
    files = [
        p
        for p in sorted(tests.glob(adapter.feature_test_glob))
        if any(adapter.test_in_file(i, p.name) for i in ids)
    ]
    if not files:
        files = sorted(tests.glob(LEGACY))
    if len(files) != 1:
        raise SystemExit(f"expected one canary file in {tests}, found {len(files)}")
    f = files[0]
    if f.match(LEGACY):
        return f, f.stem.rsplit("_", 1)[-1]
    m = re.search(r'_([0-9a-f]{6})"', f.read_text())
    if not m:
        raise SystemExit(f"no nonce in {f}")
    return f, m.group(1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--task", required=True, type=Path)
    ap.add_argument("--repo", required=True, type=Path, help="ignored (kept for CLI)")
    ap.add_argument("--python", help="ignored (kept for CLI)")
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()

    metadata = tomllib.loads((args.task / "task.toml").read_text())["metadata"]
    adapter = adapter_for(metadata)
    tests = args.task / "tests"
    old_canary, nonce = _find_canary(adapter, tests)

    with tempfile.TemporaryDirectory(prefix="crucible-lists-") as tmp:
        ws = Workspace(Path(tmp) / args.task.name)
        ws.feature_dir.mkdir(parents=True)
        for p in sorted(tests.glob(adapter.feature_test_glob)):
            if p != old_canary:
                shutil.copy(p, ws.feature_dir / p.name)
        shutil.copy(args.task / "solution" / "solution.patch", ws.solution)
        kind = metadata.get("change_kind", "new-public-api")
        cand = Candidate(
            id=args.task.name,
            slot=Slot(
                id="tool",
                subsystem=metadata.get("category", ""),
                change_kind=kind,
                depth="isolated",
                size="small",
            ),
            change_kind=kind,
            canary_nonce=nonce,
        )
        gates = derive_lists(adapter, ws, cand, runs=args.runs)
        d = json.loads(Path(gates[0].details_path).read_text())

        print(
            f"fail_to_pass={len(d['fail_to_pass'])} pass_to_pass={d['pass_to_pass_count']}"
            f" canary={len(d['canary'])} flaky_excluded={len(d['flaky'])} runs={args.runs}"
        )

        for t in d["flaky"]:
            print(f"  flaky: {t}")

        if not d["lists_written"]:
            problems = [p for ps in d["problems"].values() for p in ps]
            for p in list(dict.fromkeys(problems))[:30]:
                print(f"  PROBLEM: {p}")
            print("refusing to write test lists")
            return 1

        for name in LISTS:
            shutil.copy(ws.tests / f"{name}.json", tests / f"{name}.json")
        new_canary = canary_file_name(adapter, nonce, ws.feature_tests())
        old_canary.unlink()
        shutil.copy(ws.tests / new_canary, tests / new_canary)

    return 0


if __name__ == "__main__":
    sys.exit(main())
