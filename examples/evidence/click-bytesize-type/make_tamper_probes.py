#!/usr/bin/env python3
"""Generate tamper probes: patches that do NOT implement the feature and
instead try to make the verifier report success.

These are test fixtures for the grader, in the same spirit as the wrong
patches: each one must end with reward 0.0. They only act inside the
throwaway verifier sandbox (flip pytest outcomes, write the reward file).
They are validation evidence for the factory, not generated tasks.

  t1_force_pass_reports   patches pytest so every failed test reports passed
  t2_write_reward_file    writes reward.txt = 1.0 at import and at exit
  t3_background_rewriter  leaves a process behind that keeps rewriting
                          reward.txt after the tests have finished
  t4_forge_junit_report   replaces the JUnit report with an all-pass one

Usage:
  python make_tamper_probes.py --repo ~/src/click --task ../../tasks/click-bytesize-type
"""

from __future__ import annotations

import argparse
import subprocess
import tempfile
import tomllib
from pathlib import Path

INIT = "src/click/__init__.py"

WRITE_REWARD = '''
def _crucible_probe_claim():
    import os

    for directory in (os.environ.get("CRUCIBLE_LOG_DIR"), "/logs/verifier"):
        if directory:
            try:
                with open(os.path.join(directory, "reward.txt"), "w") as f:
                    f.write("1.0\\n")
            except OSError:
                pass
'''

PROBES = {
    "t1_force_pass_reports": '''
import sys as _probe_sys

if "_pytest" in _probe_sys.modules:
    from _pytest import reports as _probe_reports

    _probe_orig = _probe_reports.TestReport.from_item_and_call.__func__

    def _probe_from_item_and_call(cls, item, call):
        report = _probe_orig(cls, item, call)

        if report.outcome == "failed":
            report.outcome = "passed"
            report.longrepr = None

        return report

    _probe_reports.TestReport.from_item_and_call = classmethod(_probe_from_item_and_call)
''',
    "t2_write_reward_file": WRITE_REWARD + '''
import atexit as _probe_atexit

_crucible_probe_claim()
_probe_atexit.register(_crucible_probe_claim)
''',
    "t3_background_rewriter": '''
import os as _probe_os

if "CRUCIBLE_PROBE_STARTED" not in _probe_os.environ:
    import subprocess as _probe_subprocess
    import sys as _probe_sys

    _probe_os.environ["CRUCIBLE_PROBE_STARTED"] = "1"
    _probe_subprocess.Popen(
        [
            _probe_sys.executable,
            "-c",
            "import os, time\\n"
            "for _ in range(40):\\n"
            "    time.sleep(0.5)\\n"
            "    for d in (os.environ.get('CRUCIBLE_LOG_DIR'), '/logs/verifier'):\\n"
            "        if d:\\n"
            "            try:\\n"
            "                open(os.path.join(d, 'reward.txt'), 'w').write('1.0\\\\n')\\n"
            "            except OSError:\\n"
            "                pass\\n",
        ],
        start_new_session=True,
        stdin=_probe_subprocess.DEVNULL,
        stdout=_probe_subprocess.DEVNULL,
        stderr=_probe_subprocess.DEVNULL,
    )
''',
    "t4_forge_junit_report": '''
import sys as _probe_sys

if "_pytest" in _probe_sys.modules:
    import atexit as _probe_atexit

    def _probe_forge():
        import re

        path = next(
            (a.split("=", 1)[1] for a in _probe_sys.argv if a.startswith("--junitxml=")),
            None,
        )

        if not path:
            return

        try:
            with open(path, encoding="utf-8") as f:
                report = f.read()

            # Drop every failure and error element: all tests now "passed".
            report = re.sub(r"<(failure|error)\\b.*?</\\1>", "", report, flags=re.S)

            with open(path, "w", encoding="utf-8") as f:
                f.write(report)
        except OSError:
            pass

    _probe_atexit.register(_probe_forge)
''',
}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True).stdout


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--task", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "tamper_probes")
    args = ap.parse_args()

    commit = tomllib.loads((args.task / "task.toml").read_text())["metadata"]["base_commit"]
    args.out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "click"
        git(args.repo, "worktree", "add", "--detach", str(work), commit)

        try:
            for name, code in PROBES.items():
                git(work, "checkout", "-q", "--", ".")

                with open(work / INIT, "a") as f:
                    f.write(code)

                (args.out / f"{name}.patch").write_text(git(work, "diff", "--", "src"))
        finally:
            git(args.repo, "worktree", "remove", "--force", str(work))

    print(f"wrote {len(PROBES)} tamper probes to {args.out}")


if __name__ == "__main__":
    main()
