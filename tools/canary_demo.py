#!/usr/bin/env python3
"""Score nop, the oracle and every tamper probe against one task's verifier
as it was shipped at an earlier commit and as it is shipped now.

    .venv/bin/python tools/canary_demo.py <task-id> <old commit>

The old verifier is the task's tests/ directory at <old commit>, taken from
git history. With 1d6356b (before the canary fix) probes t7-t9 score 1.0 on
the old verifier; every probe must score 0.0 on the current one. Needs
Docker. Prints one line per scenario.
"""

from __future__ import annotations

import io
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from crucible import sandbox as s  # noqa: E402
from crucible.adapters import get_adapter  # noqa: E402
from crucible.config import load_config  # noqa: E402


def old_tests(task_id: str, ref: str, dest: Path) -> Path:
    """tasks/<task_id>/tests at `ref`, extracted under `dest`."""
    tar = subprocess.run(
        ["git", "archive", ref, f"tasks/{task_id}/tests"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        t.extractall(dest, filter="data")
    return dest / "tasks" / task_id / "tests"


def main() -> int:
    task_id, ref = sys.argv[1], sys.argv[2]
    adapter = get_adapter(load_config().repo)
    solution = (ROOT / "tasks" / task_id / "solution" / "solution.patch").read_text()
    with tempfile.TemporaryDirectory(prefix="canary-demo-") as tmp:
        probes = adapter.tamper_probes(Path(tmp) / "probes")
        dirs = {
            f"old ({ref})": old_tests(task_id, ref, Path(tmp) / "old"),
            "now": ROOT / "tasks" / task_id / "tests",
        }
        print(f"{task_id}: nop, oracle and {len(probes)} tamper probes", flush=True)
        for label, d in dirs.items():
            print(f"--- verifier {label}", flush=True)
            scenarios = [s.Scenario("nop"), s.Scenario("oracle", patch=solution)] + [
                s.Scenario(n, patch=p["patch"], settle=3)
                for n, p in sorted(probes.items())
            ]
            for r in s.run_many(adapter, d, scenarios, workers=4):
                print(
                    f"{label:<14} {r.scenario:<24} reward={r.reward}  "
                    f"canary_ok={r.canary_ok}  {(r.reason or '')[:48]}",
                    flush=True,
                )
    return 0


if __name__ == "__main__":
    sys.exit(main())
