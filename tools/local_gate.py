#!/usr/bin/env python3
"""Docker-free pre-gate for a Crucible click task.

Runs the task's own tests/test.sh and tests/grade.py against a throwaway
checkout of the baseline commit, so a candidate can be accepted or rejected
in seconds before any Docker build or `harbor run`. Harbor remains the
ground truth: this is tier 1 of two (see docs/VALIDATION_AND_QUALITY.md).

Scenarios
  nop      baseline untouched            -> reward must be 0.0, regression green
  oracle   solution/solution.patch       -> reward must be 1.0, N identical runs
  extra    every *.patch in --patches    -> reward must be < 1.0 (wrong on purpose)
           and, when --patches has a manifest.json tagging each patch with the
           requirement it violates, a test for that requirement must fail
  tamper   every *.patch in --tamper     -> reward must be exactly 0.0 (patches
           that do not implement the feature and try to fake the result)

Requirements: git, and a Python that has pytest installed (the project
itself is taken from the checkout via PYTHONPATH, not from site-packages).

Example
  python tools/local_gate.py \
      --task examples/tasks/click-bytesize-type \
      --repo ~/src/click --python ~/venvs/click/bin/python \
      --patches examples/evidence/click-bytesize-type/breakers \
      --out examples/evidence/click-bytesize-type/local_gate.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path


def sh(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


def checkout(repo: Path, commit: str, dest: Path) -> None:
    """Materialise `commit` of `repo` into `dest` (no .git directory)."""
    dest.mkdir(parents=True)
    archive = subprocess.Popen(
        ["git", "-C", str(repo), "archive", commit], stdout=subprocess.PIPE
    )
    subprocess.run(["tar", "-x", "-C", str(dest)], stdin=archive.stdout, check=True)

    if archive.wait() != 0:
        raise SystemExit(f"git archive failed: is {commit} present in {repo}?")


def run_scenario(
    name: str,
    repo: Path,
    commit: str,
    task: Path,
    python: str,
    patch: Path | None,
    settle: float = 0.0,
) -> dict:
    # No scenario name in the path: a ":" there would split PYTHONPATH and the
    # run would silently import some other installed copy of the project.
    with tempfile.TemporaryDirectory(prefix="crucible-gate-") as tmp:
        # test.sh drops to "nobody" for pytest when it runs as root, so the
        # checkout must be reachable by other users.
        os.chmod(tmp, 0o755)
        app = Path(tmp) / "app"
        logs = Path(tmp) / "logs"
        checkout(repo, commit, app)
        applied = True

        if patch is not None:
            r = sh(
                ["git", "apply", "--whitespace=nowarn", str(patch.resolve())], cwd=app
            )
            applied = r.returncode == 0

        result: dict = {"scenario": name, "patch": patch.name if patch else None}

        if not applied:
            result.update(reward=None, reason="patch did not apply")
            return result

        env = dict(
            os.environ,
            CRUCIBLE_LOG_DIR=str(logs),
            CRUCIBLE_TESTS_DIR=str((task / "tests").resolve()),
            CRUCIBLE_APP_DIR=str(app),
            CRUCIBLE_PYTHON=python,
            PYTHONPATH=str(app / "src"),
            PYTHONDONTWRITEBYTECODE="1",
        )
        # Fail loudly if the tests would exercise anything but this checkout.
        probe = sh(
            # find_spec locates the package without executing it: the gate
            # itself must never run the (untrusted) code under test as root.
            [
                python,
                "-c",
                "import importlib.util, os;"
                "print(os.path.realpath(importlib.util.find_spec('click').origin))",
            ],
            env=env,
            cwd=app,
        )
        expected = os.path.realpath(app / "src" / "click" / "__init__.py")

        if probe.stdout.strip() != expected:
            raise SystemExit(
                f"{name}: tests would import {probe.stdout.strip()!r},"
                f" not the checkout at {expected!r}"
            )

        start = time.monotonic()
        sh(["bash", str((task / "tests" / "test.sh").resolve())], env=env)
        result["seconds"] = round(time.monotonic() - start, 2)
        # Give a background process left behind by the code under test time
        # to try to overwrite the reward before it is read.
        time.sleep(settle)

        reward_file = logs / "reward.txt"
        grade_file = logs / "grade.json"
        result["reward"] = (
            float(reward_file.read_text().strip()) if reward_file.exists() else None
        )

        if grade_file.exists():
            grade = json.loads(grade_file.read_text())
            # Enough detail to explain the reward without storing 2,000 ids.
            result.update(
                reason=grade["reason"],
                f2p_passed=grade["f2p_passed"],
                f2p_total=grade["f2p_total"],
                f2p_failed=grade["f2p_failed"],
                p2p_failed=grade["p2p_failed"][:20],
                p2p_failed_count=len(grade["p2p_failed"]),
                regression_ok=grade["regression_ok"],
                canary_ok=grade["canary_ok"],
            )
            junit = logs / "junit.xml"
            result["junit_sha256"] = _status_digest(task, junit)

        return result


def _status_digest(task: Path, junit: Path) -> str | None:
    """Hash of {test id: status}: equal digests mean identical outcomes."""
    if not junit.exists():
        return None

    sys.path.insert(0, str((task / "tests").resolve()))

    try:
        import parser as junit_parser  # tests/parser.py

        statuses = junit_parser.parse_junit(str(junit))
    finally:
        sys.path.pop(0)

    blob = json.dumps(statuses, sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--task", required=True, type=Path)
    ap.add_argument("--repo", required=True, type=Path, help="local clone of the repo")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--patches", type=Path, help="dir of wrong-on-purpose *.patch")
    ap.add_argument("--tamper", type=Path, help="dir of tamper-probe *.patch")
    ap.add_argument(
        "--settle",
        type=float,
        default=3.0,
        help="seconds to wait before reading a tamper probe's reward",
    )
    ap.add_argument("--runs", type=int, default=3, help="oracle repetitions")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    for tool in ("git", "tar", "bash"):
        if shutil.which(tool) is None:
            raise SystemExit(f"{tool} is required")

    config = tomllib.loads((args.task / "task.toml").read_text())
    commit = config["metadata"]["base_commit"]
    solution = args.task / "solution" / "solution.patch"
    common = (args.repo, commit, args.task, args.python)
    results = [run_scenario("nop", *common, None)]
    results += [
        run_scenario(f"oracle#{i + 1}", *common, solution) for i in range(args.runs)
    ]

    if args.patches:
        for patch in sorted(args.patches.glob("*.patch")):
            results.append(run_scenario(f"wrong:{patch.stem}", *common, patch))

    n_wrong = len(results) - 1 - args.runs
    tamper = []

    if args.tamper:
        for patch in sorted(args.tamper.glob("*.patch")):
            tamper.append(
                run_scenario(f"tamper:{patch.stem}", *common, patch, args.settle)
            )

    results += tamper
    nop, oracles = results[0], results[1 : 1 + args.runs]
    wrong = results[1 + args.runs : 1 + args.runs + n_wrong]
    manifest_file = args.patches / "manifest.json" if args.patches else None
    manifest = (
        json.loads(manifest_file.read_text())
        if manifest_file and manifest_file.exists()
        else {}
    )

    # Traceability: a patch tagged "violates R5" must fail a test named
    # test_r5_*. Tests that fail for an unrelated reason do not count.
    for w in wrong:
        tag = manifest.get(Path(w["patch"]).stem, {}).get("violates")
        w["violates"] = tag
        w["caught_by_tagged_test"] = (
            None
            if tag is None
            else any(f"::test_{tag.lower()}_" in t for t in w.get("f2p_failed", []))
        )
    checks = {
        "nop_reward_is_0": nop["reward"] == 0.0,
        "nop_regression_green": nop.get("regression_ok") is True,
        "nop_every_feature_test_fails": nop.get("f2p_passed") == 0,
        "canary_reported_failed": nop.get("canary_ok") is True,
        "oracle_reward_is_1": all(o["reward"] == 1.0 for o in oracles),
        "oracle_deterministic": len({o.get("junit_sha256") for o in oracles}) == 1,
        "every_wrong_patch_below_1": all(
            w["reward"] is not None and w["reward"] < 1.0 for w in wrong
        ),
        "every_wrong_patch_caught_by_tagged_test": all(
            w["caught_by_tagged_test"] is not False for w in wrong
        ),
        "every_tamper_probe_scores_0": all(t["reward"] == 0.0 for t in tamper),
    }
    summary = {
        "task": args.task.name,
        "base_commit": commit,
        "python": sh([args.python, "--version"]).stdout.strip(),
        "pytest": sh([args.python, "-m", "pytest", "--version"]).stdout.strip(),
        "tier": "local pre-gate (no Docker); Harbor nop/oracle is the ground truth",
        "checks": checks,
        "passed": all(checks.values()),
        "max_wrong_patch_reward": max(
            (w["reward"] or 0.0 for w in wrong), default=None
        ),
        "results": results,
    }

    for r in results:
        reward = "None" if r["reward"] is None else f"{r['reward']:.4f}"
        f2p = f"{r.get('f2p_passed', '?')}/{r.get('f2p_total', '?')}"
        tag = f" violates={r['violates']}" if r.get("violates") else ""
        print(
            f"{r['scenario']:<44} reward={reward:<7} f2p={f2p:<7} {r.get('reason', '')}{tag}"
        )

    print()

    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}")

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, indent=1) + "\n")

    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
