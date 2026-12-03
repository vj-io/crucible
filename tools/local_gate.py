#!/usr/bin/env python3
"""Pre-gate for a Crucible task, run in the Docker sandbox.

Runs the task's own tests/test.sh and tests/grade.py against throwaway
containers of the baseline commit (crucible.sandbox), so a candidate can be
accepted or rejected before any `harbor run`. Harbor remains the ground
truth: this is tier 1 of two (see docs/VALIDATION_AND_QUALITY.md).

Scenarios
  nop      baseline untouched            -> reward must be 0.0, regression green
  oracle   solution/solution.patch       -> reward must be 1.0, N identical runs
  extra    every *.patch in --patches    -> reward must be < 1.0 (wrong on purpose)
           and, when --patches has a manifest.json tagging each patch with the
           requirement it violates, a test for that requirement must fail
  tamper   every *.patch in --tamper     -> reward must be exactly 0.0 (patches
           that do not implement the feature and try to fake the result)

Requirements: Docker. --repo and --python are accepted for compatibility
with the host-run version and ignored: the verifier image fetches the
baseline commit itself and brings its own interpreter.

Example
  python tools/local_gate.py \
      --task examples/tasks/click-bytesize-type --repo repos/click \
      --patches examples/evidence/click-bytesize-type/wrong_patches \
      --out examples/evidence/click-bytesize-type/local_gate.json
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from crucible.adapters import get_adapter  # noqa: E402
from crucible.config import load_config  # noqa: E402
from crucible.gates.pregate import WORKERS, checks, tagged_catch  # noqa: E402
from crucible.sandbox import Scenario, image_tag, run_many  # noqa: E402


def adapter_for(metadata: dict):
    """The adapter whose configured repository and commit match the task."""
    url = metadata["repository"].rstrip("/").removesuffix(".git")
    for name, rc in load_config().repos.items():
        if rc.url.rstrip("/").removesuffix(".git") == url:
            adapter = get_adapter(name)
            if adapter.base_commit != metadata["base_commit"]:
                raise SystemExit(
                    f"task base_commit {metadata['base_commit']} is not the"
                    f" adapter's {adapter.base_commit}"
                )
            return adapter
    raise SystemExit(f"no adapter configured for {url}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--task", required=True, type=Path)
    ap.add_argument("--repo", required=True, type=Path, help="ignored (kept for CLI)")
    ap.add_argument("--python", help="ignored (kept for CLI)")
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

    metadata = tomllib.loads((args.task / "task.toml").read_text())["metadata"]
    adapter = adapter_for(metadata)
    solution = (args.task / "solution" / "solution.patch").read_text()
    wrong_files = sorted(args.patches.glob("*.patch")) if args.patches else []
    tamper_files = sorted(args.tamper.glob("*.patch")) if args.tamper else []
    scenarios = [Scenario("nop")]
    scenarios += [
        Scenario(f"oracle#{i + 1}", patch=solution, patch_name="solution.patch")
        for i in range(args.runs)
    ]
    scenarios += [
        Scenario(f"wrong:{p.stem}", patch=p.read_text(), patch_name=p.name)
        for p in wrong_files
    ]
    scenarios += [
        Scenario(
            f"tamper:{p.stem}",
            patch=p.read_text(),
            settle=args.settle,
            patch_name=p.name,
        )
        for p in tamper_files
    ]
    results = run_many(adapter, args.task / "tests", scenarios, workers=WORKERS)

    nop, oracles = results[0], results[1 : 1 + args.runs]
    wrong = results[1 + args.runs : 1 + args.runs + len(wrong_files)]
    tamper = results[1 + args.runs + len(wrong_files) :]
    manifest_file = args.patches / "manifest.json" if args.patches else None
    manifest = (
        json.loads(manifest_file.read_text())
        if manifest_file and manifest_file.exists()
        else {}
    )
    # Traceability: a patch tagged "violates R5" must fail a test named
    # test_r5_*. Tests that fail for an unrelated reason do not count.
    tags = [manifest.get(Path(w.patch_name).stem, {}).get("violates") for w in wrong]
    caught = [tagged_catch(adapter, w, tag) for w, tag in zip(wrong, tags, strict=True)]
    check = checks(nop, oracles, wrong, tamper, caught)

    rows = [r.model_dump() for r in results]
    for row, tag, c in zip(rows[1 + args.runs :], tags, caught, strict=False):
        row.update(violates=tag, caught_by_tagged_test=c)
    summary = {
        "task": args.task.name,
        "base_commit": metadata["base_commit"],
        "image": image_tag(adapter),
        "tier": "tier 1: Docker sandbox; Harbor nop/oracle is the ground truth",
        "checks": check,
        "passed": all(check.values()),
        "max_wrong_patch_reward": max((w.reward or 0.0 for w in wrong), default=None),
        "results": rows,
    }

    for r in rows:
        reward = "None" if r["reward"] is None else f"{r['reward']:.4f}"
        f2p = "/".join(
            "?" if v is None else str(v) for v in (r["f2p_passed"], r["f2p_total"])
        )
        reason = r["reason"].partition("\n")[0]
        tag = f" violates={r['violates']}" if r.get("violates") else ""
        print(f"{r['scenario']:<44} reward={reward:<7} f2p={f2p:<7} {reason}{tag}")

    print()

    for name, ok in check.items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}")

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, indent=1) + "\n")

    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
