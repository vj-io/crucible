"""F7, G1-G3: derive fail-to-pass, pass-to-pass and canary lists.

The whole suite (upstream tests, hidden feature tests, canary) runs on the
baseline and on baseline+solution, `runs` times each, in the Docker
sandbox. The lists are written into the candidate's tests/ only when all
three gates pass; otherwise tests/ is left without lists, so nothing
downstream can score a patch against stale ones.
"""

from __future__ import annotations

import time
from collections.abc import Collection
from pathlib import Path

from crucible.models import GateResult
from crucible.sandbox import Scenario, run_many
from crucible.verifier import assemble_tests_dir, canary_file_name
from crucible.workspace import Workspace

# Docker is shared by four workers on one VM (briefs/00-common.md).
WORKERS = 4
PASSED, FAILED = "passed", "failed"


def in_modules(test_id: str, stems: set[str]) -> bool:
    """True when the junit classname names one of these test files. The
    classname is `<dir>.<file stem>`, plus `.<Class>` for a test class."""
    return any(part in stems for part in test_id.split("::", 1)[0].split("."))


def classify(
    base: list[dict[str, str]],
    solved: list[dict[str, str]],
    feature_stems: set[str],
    canary_stem: str,
    excused: Collection[str] = (),
) -> dict:
    """Pure derivation from per-run status maps. Returns the lists and the
    problems found per gate."""
    ids = sorted(set().union(*base, *solved))
    canary = [t for t in ids if in_modules(t, {canary_stem})]
    feature = [t for t in ids if t not in canary and in_modules(t, feature_stems)]
    upstream = [t for t in ids if t not in canary and t not in feature]
    statuses = lambda runs, t: [r.get(t) for r in runs]  # noqa: E731

    g1, f2p = [], []
    for t in feature:
        b, s = statuses(base, t), statuses(solved, t)
        if PASSED in b:
            g1.append(f"feature test passes on baseline: {t}")
        elif any(x != FAILED for x in b):
            g1.append(f"feature test is not 'failed' on every baseline run {b}: {t}")
        elif any(x != PASSED for x in s):
            g1.append(f"feature test fails with solution {s}: {t}")
        else:
            f2p.append(t)
    if not feature:
        g1.append("no feature tests in the report (collection error?)")
    for t in canary:
        if any(x != FAILED for x in statuses(base + solved, t)):
            g1.append(f"canary did not fail: {t}")
    if not canary:
        g1.append("no canary test in the report")

    p2p, g2, expected, flaky = [], [], [], []
    for t in upstream:
        b, s = statuses(base, t), statuses(solved, t)
        if len(set(b)) > 1:
            flaky.append(t)  # inherent: it flakes without the solution
        elif b[0] != PASSED:
            continue  # never passed at baseline: not a regression check
        elif t in excused:
            expected.append(t)
        elif all(x == PASSED for x in s):
            p2p.append(t)
        else:
            g2.append(f"regression caused by solution {s}: {t}")

    flaky_set = set(flaky)
    g3 = [
        f"status differs across solution runs {statuses(solved, t)}: {t}"
        for t in ids
        if len(set(statuses(solved, t))) > 1 and t not in flaky_set
    ]
    return {
        "fail_to_pass": f2p,
        "pass_to_pass": p2p,
        "canary": canary,
        "feature": feature,
        "flaky": flaky,
        "expected_changes": expected,
        "problems": {"G1": g1, "G2": g2, "G3": g3},
    }


def derive_lists(adapter, ws: Workspace, cand, runs: int = 3) -> list[GateResult]:
    """[G1 fail-to-pass, G2 regression, G3 determinism]. The three gates
    share one batch of containers, so the wall time is on the first."""
    start = time.monotonic()
    feature_tests = ws.feature_tests()
    # The canary imports the package under test, as a feature test does.
    module = Path(adapter.package_init).parent.name
    assemble_tests_dir(ws.tests, feature_tests, cand.canary_nonce, module=module)
    patch = ws.solution.read_text()
    scenarios = [
        Scenario(f"baseline#{i + 1}", want_statuses=True) for i in range(runs)
    ] + [
        Scenario(
            f"solution#{i + 1}",
            patch=patch,
            want_statuses=True,
            patch_name="solution.patch",
        )
        for i in range(runs)
    ]
    results = run_many(adapter, ws.tests, scenarios, workers=WORKERS)

    change_kind = cand.change_kind or cand.slot.change_kind
    # Agents name tests the way their test runner prints them; the lists use
    # report ids. The adapter maps one onto the other.
    norm = getattr(adapter, "normalize_test_id", lambda test_id: test_id)
    named = {norm(e["test"]) for e in cand.expected_changes}
    excused = named if change_kind == "behaviour-change" else set()
    broken = [
        f"{r.scenario}: {r.reason or 'no test report'}"
        for r in results
        if r.statuses is None
    ]
    if broken:
        d = {
            "fail_to_pass": [],
            "pass_to_pass": [],
            "canary": [],
            "feature": [],
            "flaky": [],
            "expected_changes": [],
            "problems": {"G1": list(broken), "G2": list(broken), "G3": list(broken)},
        }
    else:
        d = classify(
            [r.statuses for r in results[:runs]],
            [r.statuses for r in results[runs:]],
            {Path(n).stem for n in feature_tests},
            Path(canary_file_name(cand.canary_nonce, feature_tests)).stem,
            excused,
        )
    if named and not excused:
        d["problems"]["G2"].append(
            f"expected_changes ignored: change kind is {change_kind!r}, "
            "not 'behaviour-change'"
        )
    ok = not any(d["problems"].values())

    if ok:
        assemble_tests_dir(
            ws.tests,
            feature_tests,
            cand.canary_nonce,
            d["fail_to_pass"],
            d["pass_to_pass"],
            d["canary"],
            module=module,
        )
    cand.fail_to_pass = d["fail_to_pass"] if ok else []
    cand.pass_to_pass_count = len(d["pass_to_pass"]) if ok else 0
    cand.canary = d["canary"] if ok else []
    ws.save(cand)

    details = ws.write_gate_details(
        "lists",
        {
            "runs": runs,
            "lists_written": ok,
            **{k: v for k, v in d.items() if k != "pass_to_pass"},
            "pass_to_pass_count": len(d["pass_to_pass"]),
            "scenarios": [r.model_dump(exclude={"statuses"}) for r in results],
        },
    )
    p = d["problems"]
    return [
        GateResult(
            gate="G1 fail-to-pass",
            group="sound",
            priority="must",
            passed=not p["G1"],
            metrics={
                "feature_tests": len(d["feature"]),
                "fail_to_pass": len(d["fail_to_pass"]),
                "canary": len(d["canary"]),
                "problems": len(p["G1"]),
                "runs": runs,
            },
            details_path=details,
            seconds=round(time.monotonic() - start, 2),
        ),
        GateResult(
            gate="G2 regression",
            group="sound",
            priority="must",
            passed=not p["G2"],
            metrics={
                "pass_to_pass": len(d["pass_to_pass"]),
                "regressions": len(p["G2"]),
                "expected_changes": len(d["expected_changes"]),
            },
            details_path=details,
        ),
        GateResult(
            gate="G3 determinism",
            group="sound",
            priority="must",
            passed=not p["G3"],
            metrics={
                "runs": runs,
                "flaky_upstream": len(d["flaky"]),
                "nondeterministic": len(p["G3"]),
                "distinct_solution_digests": len(
                    {r.status_digest for r in results[runs:]}
                ),
            },
            details_path=details,
        ),
    ]
