#!/usr/bin/env python3
"""Derive SWE-bench-style test lists for a click task, without Docker.

Runs the whole suite (upstream tests + the task's hidden feature tests +
canary) on the baseline and on baseline+solution, `--runs` times each, and
writes into <task>/tests/:

  fail_to_pass.json  failed on every baseline run AND passed on every
                     solution run
  pass_to_pass.json  passed on every baseline run AND on every solution run
                     (tests that flake in any run are left out and reported)
  canary.json        tests in test_zz_*canary*.py (they fail on purpose)

It refuses to write lists when the task is malformed:
  * a feature test passes on the baseline (it does not test the feature)
  * a feature test fails with the solution (the solution or test is wrong)
  * an upstream test passes on the baseline but fails with the solution
    (the solution causes a regression)

Regenerate inside the task's Docker image before shipping (the pipeline's
`crucible baseline` stage does that); these lists depend on the Python and
pytest versions and on tools such as `less` being installed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from local_gate import checkout  # noqa: E402


def run_suite(repo: Path, commit: str, task: Path, python: str, patch: Path | None):
    sys.path.insert(0, str((task / "tests").resolve()))
    import parser as junit_parser  # tests/parser.py

    with tempfile.TemporaryDirectory(prefix="crucible-lists-") as tmp:
        app = Path(tmp) / "app"
        checkout(repo, commit, app)

        if patch is not None:
            subprocess.run(
                ["git", "apply", "--whitespace=nowarn", str(patch.resolve())],
                cwd=app,
                check=True,
            )

        for test_file in (task / "tests").glob("test_*.py"):
            (app / "tests" / test_file.name).write_bytes(test_file.read_bytes())

        junit = Path(tmp) / "junit.xml"
        env = dict(os.environ, PYTHONPATH=str(app / "src"), PYTHONDONTWRITEBYTECODE="1")
        subprocess.run(
            [
                python,
                "-m",
                "pytest",
                "tests",
                "-p",
                "no:cacheprovider",
                "-q",
                f"--junitxml={junit}",
            ],
            cwd=app,
            env=env,
            capture_output=True,
        )
        return junit_parser.parse_junit(str(junit))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--task", required=True, type=Path)
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()

    commit = tomllib.loads((args.task / "task.toml").read_text())["metadata"][
        "base_commit"
    ]
    solution = args.task / "solution" / "solution.patch"
    common = (args.repo, commit, args.task, args.python)
    base = [run_suite(*common, None) for _ in range(args.runs)]
    solved = [run_suite(*common, solution) for _ in range(args.runs)]

    feature_modules = {
        f"tests.{p.stem}"
        for p in (args.task / "tests").glob("test_*.py")
        if "canary" not in p.stem
    }
    canary_modules = {
        f"tests.{p.stem}" for p in (args.task / "tests").glob("test_*canary*.py")
    }
    module = lambda test_id: test_id.split("::", 1)[0]  # noqa: E731
    ids = sorted(set().union(*base, *solved))
    always = lambda runs, t, status: all(r.get(t) == status for r in runs)  # noqa: E731
    never_passes = lambda runs, t: all(r.get(t) != "passed" for r in runs)  # noqa: E731

    canary = [t for t in ids if module(t) in canary_modules]
    feature = [t for t in ids if module(t) in feature_modules]
    upstream = [t for t in ids if t not in canary and t not in feature]

    problems = []
    f2p = []

    for t in feature:
        if not never_passes(base, t):
            problems.append(f"feature test passes on baseline: {t}")
        elif not always(solved, t, "passed"):
            problems.append(f"feature test fails with solution: {t}")
        else:
            f2p.append(t)

    p2p, flaky = [], []

    for t in upstream:
        base_pass = [r.get(t) == "passed" for r in base]
        solved_pass = [r.get(t) == "passed" for r in solved]

        if all(base_pass) and all(solved_pass):
            p2p.append(t)
        elif all(base_pass) and not any(solved_pass):
            problems.append(f"regression caused by solution: {t}")
        elif any(base_pass) or any(solved_pass):
            flaky.append(t)

    for t in canary:
        if not (always(base, t, "failed") and always(solved, t, "failed")):
            problems.append(f"canary did not fail: {t}")

    print(
        f"fail_to_pass={len(f2p)} pass_to_pass={len(p2p)} canary={len(canary)} "
        f"flaky_excluded={len(flaky)} runs={args.runs}"
    )

    for t in flaky:
        print(f"  flaky: {t}")

    if problems or not f2p or not canary:
        for p in problems[:30]:
            print(f"  PROBLEM: {p}")
        print("refusing to write test lists")
        return 1

    for name, data in (
        ("fail_to_pass", f2p),
        ("pass_to_pass", p2p),
        ("canary", canary),
    ):
        (args.task / "tests" / f"{name}.json").write_text(
            json.dumps(data, indent=0) + "\n"
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
