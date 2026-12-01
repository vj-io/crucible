"""Compute the Harbor reward from a pytest JUnit report.

Stand-in for the organiser-supplied grade.py. If the official hackathon
guide ships its own grade.py, use that file unchanged instead and move the
canary check into the Crucible gates.

Reward (as reported by participants quoting the official guide):

    0.0                                  if any pass_to_pass test did not pass
    passed(fail_to_pass) / len(f2p)      otherwise

Crucible adds one fail-closed check on top: every test listed in canary.json
is written to FAIL on purpose. If a canary is reported as anything other
than "failed", the test runner was tampered with (for example by code in the
package under test patching pytest) and the reward is 0.0.

Always writes reward.txt and grade.json, and always exits 0, so Harbor never
sees a missing reward file. Standard library only; never imports the project
under test.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import parser as junit_parser  # noqa: E402  (tests/parser.py, not stdlib)


def _load_ids(path: str) -> list[str]:
    if not os.path.exists(path):
        return []

    with open(path, encoding="utf-8") as f:
        return list(json.load(f))


def grade(junit_path: str, tests_dir: str) -> dict:
    f2p = _load_ids(os.path.join(tests_dir, "fail_to_pass.json"))
    p2p = _load_ids(os.path.join(tests_dir, "pass_to_pass.json"))
    canary = _load_ids(os.path.join(tests_dir, "canary.json"))
    report: dict = {
        "reward": 0.0,
        "reason": "",
        "f2p_total": len(f2p),
        "f2p_passed": 0,
        "f2p_failed": [],
        "p2p_total": len(p2p),
        "p2p_failed": [],
        "regression_ok": False,
        "canary_ok": False,
    }

    if not f2p:
        report["reason"] = "fail_to_pass.json is missing or empty"
        return report

    try:
        results = junit_parser.parse_junit(junit_path)
    except Exception as e:  # missing file, truncated XML, ...
        report["reason"] = f"could not read junit report: {type(e).__name__}: {e}"
        return report

    bad_canaries = [t for t in canary if results.get(t) != junit_parser.FAILED]
    report["canary_ok"] = not bad_canaries

    if bad_canaries:
        report["reason"] = f"canary did not fail (runner tampered?): {bad_canaries}"
        return report

    report["p2p_failed"] = [t for t in p2p if results.get(t) != junit_parser.PASSED]
    report["regression_ok"] = not report["p2p_failed"]
    report["f2p_failed"] = [t for t in f2p if results.get(t) != junit_parser.PASSED]
    report["f2p_passed"] = len(f2p) - len(report["f2p_failed"])

    if not report["regression_ok"]:
        report["reason"] = f"{len(report['p2p_failed'])} pass_to_pass test(s) failed"
        return report

    report["reward"] = round(report["f2p_passed"] / len(f2p), 6)
    report["reason"] = "ok"
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--junit", required=True)
    ap.add_argument("--tests-dir", default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--out", default="/logs/verifier")
    args = ap.parse_args()

    report = grade(args.junit, args.tests_dir)
    os.makedirs(args.out, exist_ok=True)

    with open(os.path.join(args.out, "grade.json"), "w", encoding="utf-8") as f:
        # Keep the long failure lists readable in logs.
        json.dump(report, f, indent=1)

    with open(os.path.join(args.out, "reward.txt"), "w", encoding="utf-8") as f:
        f.write(f"{report['reward']}\n")

    print(
        f"reward={report['reward']} reason={report['reason']} "
        f"f2p={report['f2p_passed']}/{report['f2p_total']} "
        f"p2p_failed={len(report['p2p_failed'])}/{report['p2p_total']} "
        f"canary_ok={report['canary_ok']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
