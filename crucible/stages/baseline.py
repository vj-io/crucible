"""F1, G0: the upstream suite at the pinned commit, `runs` times, in the
verifier image. Writes evidence/baseline/."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from crucible.config import Dirs, load_config, rel_to_root
from crucible.models import GateResult, ScenarioResult
from crucible.sandbox import Scenario, build_image, render_verifier_dockerfile, run_many
from crucible.verifier import VERIFIER_FILES, verifier_file, write_lf

# Docker is shared by four workers on one VM (briefs/00-common.md).
WORKERS = int(os.environ.get("CRUCIBLE_BASELINE_WORKERS", "4"))
STATUSES = ("passed", "failed", "skipped", "error")


def summarize(results: list[ScenarioResult], expected: int | None) -> dict:
    """Per-run counts, the stable pass list, flaky ids and the G0 verdict."""
    maps = [r.statuses for r in results]
    rows = []
    for r in results:
        counts = {s: sum(v == s for v in (r.statuses or {}).values()) for s in STATUSES}
        rows.append(
            {
                "scenario": r.scenario,
                **counts,
                "total": len(r.statuses or {}),
                "status_digest": r.status_digest,
                "runs_as": r.runs_as,
                "seconds": r.seconds,
                "reason": r.reason if r.statuses is None else "",
            }
        )
    reported = bool(maps) and all(m is not None for m in maps)
    ids = sorted(set().union(*maps)) if reported else []
    stable = [t for t in ids if all(m.get(t) == "passed" for m in maps)]
    flaky = [t for t in ids if len({m.get(t) for m in maps}) > 1]
    matches = expected is None or all(row["passed"] == expected for row in rows)
    return {
        "runs": rows,
        "stable_pass": stable,
        "flaky": flaky,
        "expected_passed": expected,
        "matches_expected": matches if expected is not None else None,
        "passed": bool(stable) and matches,  # no report from any run: stable is empty
    }


def run(adapter, dirs: Dirs, runs: int = 3) -> dict:
    """Build the image, run the suite, write evidence/baseline/summary.json,
    stable_pass.json and one status map per run. Returns the summary, with
    the G0 GateResult under "gate"."""
    start = time.monotonic()
    tag = build_image(adapter)
    image_id = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", tag],
        capture_output=True,
        text=True,
    ).stdout.strip()
    dockerfile_sha = hashlib.sha256(
        render_verifier_dockerfile(adapter).encode()
    ).hexdigest()

    with tempfile.TemporaryDirectory(prefix="crucible-baseline-") as tmp:
        tests = Path(tmp)  # verifier files only: no feature tests, no canary
        for name in VERIFIER_FILES:
            write_lf(
                tests / name,
                verifier_file(name, getattr(adapter, "templates_dir", None)),
                name.endswith(".sh"),
            )
        results = run_many(
            adapter,
            tests,
            [Scenario(f"baseline#{i + 1}", want_statuses=True) for i in range(runs)],
            workers=min(runs, WORKERS),
        )

    s = summarize(results, getattr(adapter, "expected_baseline_passed", None))
    # click's folder is cited by the README: other repositories get their own.
    other = adapter.name != load_config().repo
    out = dirs.evidence / (f"baseline-{adapter.name}" if other else "baseline")
    out.mkdir(parents=True, exist_ok=True)
    for i, r in enumerate(results):
        write_lf(
            out / f"statuses_{i + 1}.json",
            json.dumps(r.statuses, indent=0, sort_keys=True) + "\n",
        )
    write_lf(out / "stable_pass.json", json.dumps(s["stable_pass"], indent=0) + "\n")
    gate = GateResult(
        gate="G0 baseline",
        group="sound",
        priority="must",
        passed=s["passed"],
        metrics={
            "runs": runs,
            "stable_pass": len(s["stable_pass"]),
            "flaky": len(s["flaky"]),
            "min_passed": min((row["passed"] for row in s["runs"]), default=None),
            "expected_passed": s["expected_passed"],
            "matches_expected": s["matches_expected"],
        },
        details_path=rel_to_root(out / "summary.json"),
        seconds=round(time.monotonic() - start, 2),
    )
    summary = {
        "repository": adapter.repo_url,
        "base_commit": adapter.base_commit,
        "image": tag,
        "image_id": image_id,
        "dockerfile_sha256": dockerfile_sha,
        "runs": s["runs"],
        "stable_pass_count": len(s["stable_pass"]),
        "flaky": s["flaky"],
        "expected_passed": s["expected_passed"],
        "matches_expected": s["matches_expected"],
        "gate": gate.model_dump(),
    }
    write_lf(out / "summary.json", json.dumps(summary, indent=1) + "\n")
    return summary
