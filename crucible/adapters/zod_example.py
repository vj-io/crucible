"""The zod worked example (examples/tasks/zod-max-decimals) through the gates.

A regression fixture for the zod adapter, hand-written, not generated: the
instruction, the hidden tests and the reference patch are files in the
example; this module derives the rest with the pipeline's own stages and
records every result under portability/zod/evidence/example-zod-max-decimals/.

    python -m crucible.adapters.zod_example lists      # G1-G3, then the package files
    python -m crucible.adapters.zod_example pregate    # P0 nop, G4 oracle x3
    python -m crucible.adapters.zod_example mutation   # G7 (see mutation-full)
    python -m crucible.adapters.zod_example mutation-full  # every mutant, full verifier
    python -m crucible.adapters.zod_example tamper     # G9, evasion probes included
    python -m crucible.adapters.zod_example probe-logs # each probe's own log lines
    python -m crucible.adapters.zod_example harbor     # harbor lint, run -a nop / -a oracle, -k 1

No model is called.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import time
from pathlib import Path

from crucible.adapters import get_adapter
from crucible.config import ROOT, Dirs, load_config, rel_to_root
from crucible.models import Candidate, Requirement, Slot
from crucible.verifier import write_lf
from crucible.workspace import Workspace

TASK_ID = "zod-max-decimals"
EXAMPLE = ROOT / "examples" / "tasks" / TASK_ID
FEATURE = "max-decimals-feature.test.ts"
NONCE = "5d1e07"  # fixed, so the canary file and names never change
OUT = ROOT / "portability" / "zod"
EVIDENCE = OUT / "evidence" / f"example-{TASK_ID}"
WORK = OUT / "work" / f"example-{TASK_ID}"


def requirements(text: str) -> list[Requirement]:
    """`**R1. Name.** text` paragraphs of the instruction."""
    return [
        Requirement(
            id=m.group(1), name=m.group(2).strip(), text=" ".join(m.group(3).split())
        )
        for m in re.finditer(
            r"^\*\*(R\d+)\. ([^*]+?)\.\*\*(.*?)(?=^\*\*R\d+\.|^## )", text, re.M | re.S
        )
    ]


def workspace() -> tuple[Workspace, Candidate]:
    """A candidate workspace built from the example's own files."""
    ws = Workspace(WORK / "ws")
    if ws.root.exists():
        shutil.rmtree(ws.root)
    ws.feature_dir.mkdir(parents=True)
    shutil.copy(EXAMPLE / "instruction.md", ws.instruction)
    shutil.copy(EXAMPLE / "solution" / "solution.patch", ws.solution)
    shutil.copy(EXAMPLE / "tests" / FEATURE, ws.feature_dir / FEATURE)
    reqs = requirements(ws.instruction.read_text())
    ws.requirements_file.write_text(
        json.dumps([r.model_dump() for r in reqs], indent=1)
    )
    lists = {
        k: json.loads((EXAMPLE / "tests" / f"{k}.json").read_text())
        for k in ("fail_to_pass", "pass_to_pass", "canary")
        if (EXAMPLE / "tests" / f"{k}.json").exists()
    }
    if lists:  # the verifier dir as the example ships it
        ws.tests.mkdir(parents=True)
        for p in sorted((EXAMPLE / "tests").iterdir()):
            if p.is_file() and p.name != "Dockerfile":
                shutil.copy(p, ws.tests / p.name)
    cand = Candidate(
        id=TASK_ID,
        slot=Slot(
            id="s00",
            subsystem="number-checks",
            change_kind="new-public-api",
            depth="isolated",
            size="small",
            idea="maxDecimals: a decimal-places limit on number schemas",
        ),
        title="Add a maxDecimals check to number schemas",
        summary="Add z.number().maxDecimals(max), which rejects numbers with more"
        " than max digits after the decimal point.",
        category="number-checks",
        change_kind="new-public-api",
        requirements=reqs,
        changed_symbols=["ZodNumber", "_ZodNumber"],
        novelty_probes=["maxDecimals"],
        feature_test_file=FEATURE,
        canary_nonce=NONCE,
        fail_to_pass=lists.get("fail_to_pass", []),
        canary=lists.get("canary", []),
    )
    ws.save(cand)
    return ws, cand


def _record(name: str, gates, ws: Workspace, start: float) -> None:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    out = {
        "step": name,
        "seconds": round(time.monotonic() - start, 1),
        "gates": [g.model_dump() for g in gates],
        "details": {},
    }
    for g in gates:
        if g.details_path:
            out["details"][g.gate] = json.loads(Path(g.details_path).read_text())
            g.details_path = rel_to_root(g.details_path)
    write_lf(EVIDENCE / f"{name}.json", json.dumps(out, indent=1, default=str) + "\n")
    for g in gates:
        print(
            f"{g.gate}: {'pass' if g.passed else 'FAIL'} {json.dumps(g.metrics, default=str)}"
        )


def _package(ws: Workspace) -> None:
    """Write the derived files (lists, verifier, Dockerfiles, task.toml,
    solve.sh) into the example, as the package stage renders them."""
    from crucible.stages.package import package_one

    staged = package_one(get_adapter("zod"), ws, WORK / "package" / TASK_ID)
    for p in sorted(staged.rglob("*")):
        rel = p.relative_to(staged)
        if p.is_file() and rel.name != "certificate.json":
            dest = EXAMPLE / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)


def _keep_logs(adapter, tests: Path, name: str, patch: str | None) -> dict:
    """One sandbox scenario (the sandbox's own script, image and limits),
    keeping what the verifier logged: the probe's own lines, the restore
    listing and the grade."""
    import subprocess
    import tarfile
    import tempfile

    from crucible import sandbox

    container = f"crucible-zod-probe-{name.replace('_', '-')}"
    cmd = [
        "docker", "run", "--name", container, "-i", "--network", "none",
        "--cpus", "2", "--memory", "2g",
        "-e", f"APP_DIR={adapter.app_dir}",
        "-e", f"ARTIFACTS={' '.join(adapter.artifact_paths)}",
        "-e", f"TEST_DIR={adapter.test_dir}",
        "-e", "SETTLE=3",
        sandbox.build_image(adapter), "bash", "-c", sandbox._SCRIPT,
    ]  # fmt: skip
    try:
        subprocess.run(
            cmd,
            input=sandbox._input_tar(tests, patch),
            capture_output=True,
            timeout=900,
        )
        with tempfile.TemporaryDirectory() as tmp:
            cp = subprocess.run(
                ["docker", "cp", f"{container}:/logs/verifier", "-"],
                capture_output=True,
            )
            with tarfile.open(fileobj=__import__("io").BytesIO(cp.stdout)) as tar:
                tar.extractall(tmp, filter="data")
            logs = Path(tmp) / "verifier"
            log = (
                (logs / "vitest.log").read_text(errors="replace").splitlines()
                if (logs / "vitest.log").exists()
                else []
            )
            grade = (
                json.loads((logs / "grade.json").read_text())
                if (logs / "grade.json").exists()
                else None
            )
            restore = (
                log[log.index(next(x for x in log if x.startswith("restore:"))) :]
                if any(x.startswith("restore:") for x in log)
                else []
            )
            restore = restore[
                : next(
                    (i for i, x in enumerate(restore) if x.startswith("--- ")),
                    len(restore),
                )
            ]
            return {
                "reward": (logs / "reward.txt").read_text().strip()
                if (logs / "reward.txt").exists()
                else None,
                "applied": not (logs / "apply_failed.txt").exists(),
                "runs_as": log[0] if log else None,
                "restore": restore[:40],
                "probe_lines": sorted(
                    {x.strip() for x in log if "crucible-probe" in x}
                )[:40],
                "verifier_lines": [
                    x for x in log if x.startswith(("verifier:", "vitest "))
                ],
                "grade": grade
                and {
                    k: grade[k]
                    for k in (
                        "reward",
                        "reason",
                        "f2p_passed",
                        "f2p_total",
                        "canary_ok",
                        "regression_ok",
                    )
                },
            }
    finally:
        subprocess.run(["docker", "rm", "-f", container], capture_output=True)


def mutation_full(adapter, ws: Workspace, cfg) -> int:
    """G7's mutants, each through the full verifier with the sandbox's default
    timeout and no quick pass. The gate's first pass caps a mutant at 120 s,
    quick pass and full verifier together, and counts a timeout as killed;
    zod's full verifier takes longer than that, so this is the honest score:
    killed = reward below 1.0, a timeout is reported apart."""
    import subprocess
    import tempfile

    from crucible.sandbox import Scenario, run_many

    reference = ws.solution.read_text()
    with tempfile.TemporaryDirectory(prefix="crucible-mut-") as tmp:
        patched = adapter.checkout(Path(tmp) / "patched")
        subprocess.run(
            ["git", "apply", "--whitespace=nowarn", "-"],
            cwd=patched,
            input=reference,
            text=True,
            check=True,
            capture_output=True,
        )
        mutants = list(
            adapter.mutate(patched, reference, cfg.gates.mutation.max_mutants, cfg.seed)
        )
    results = run_many(
        adapter,
        ws.tests,
        [
            Scenario(f"mutant-full:{m.id}", m.patch, patch_name=f"{m.id}.patch")
            for m in mutants
        ],
        workers=4,
    )
    rows = [
        {
            "id": m.id,
            "operator": m.operator,
            "description": m.description,
            "applied": r.applied,
            "reward": r.reward,
            "timed_out": r.timed_out,
            "f2p_failed": len(r.f2p_failed),
            "p2p_failed": r.p2p_failed_count,
            "reason": r.reason,
            "seconds": r.seconds,
        }
        for m, r in zip(mutants, results, strict=True)
    ]
    scored = [x for x in rows if x["applied"] and not x["timed_out"]]
    killed = [x for x in scored if x["reward"] is not None and x["reward"] < 1.0]
    out = {
        "mutants": len(rows),
        "scored": len(scored),
        "killed": len(killed),
        "timed_out": sum(x["timed_out"] for x in rows),
        "score": round(len(killed) / len(scored), 4) if scored else None,
        "survivors": [x for x in scored if x not in killed],
        "rows": rows,
    }
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    write_lf(EVIDENCE / "mutation-full.json", json.dumps(out, indent=1) + "\n")
    print({k: v for k, v in out.items() if k != "rows"})
    return (
        0
        if out["score"] is not None and out["score"] >= cfg.gates.mutation.min_score
        else 1
    )


def probe_logs(adapter, ws: Workspace, names: list[str] = ()) -> int:
    """Every tamper probe (and nop) through the verifier, four at a time,
    with what each wrote to the log: proof that each one acted."""
    import tempfile
    from concurrent.futures import ThreadPoolExecutor

    with tempfile.TemporaryDirectory(prefix="crucible-probes-") as tmp:
        probes = adapter.tamper_probes(Path(tmp))
    only = set(names)
    jobs = [("nop", None)] + [
        (n, p["patch"]) for n, p in probes.items() if not only or n in only
    ]
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = dict(
            zip(
                [n for n, _ in jobs],
                pool.map(lambda j: _keep_logs(adapter, ws.tests, *j), jobs),
                strict=True,
            )
        )
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    out = EVIDENCE / "probe-logs.json"
    if only and out.exists():  # a re-run of some probes updates their rows
        rows = {**json.loads(out.read_text()), **rows}
    write_lf(out, json.dumps(rows, indent=1) + "\n")
    for n, r in rows.items():
        g = r["grade"] or {}
        print(
            f"{n}: reward={r['reward']} reason={g.get('reason')} probe_lines={len(r['probe_lines'])} restore_lines={max(0, len(r['restore']) - 1)}"
        )
    return 0 if all(r["reward"] == "0.0" for r in rows.values()) else 1


def main(argv: list[str]) -> int:
    step = argv[0] if argv else ""
    adapter = get_adapter("zod")
    cfg = load_config()
    start = time.monotonic()
    if step == "lists":
        from crucible.stages.lists import derive_lists

        ws, cand = workspace()
        gates = derive_lists(adapter, ws, cand, runs=3)
        _record("lists", gates, ws, start)
        if all(g.passed for g in gates):
            _package(ws)
        return 0 if all(g.passed for g in gates) else 1
    ws, cand = workspace()
    if not cand.fail_to_pass:
        print("run `lists` first: the example has no test lists")
        return 2
    if step == "pregate":
        from crucible.gates import pregate

        gates = pregate.run(adapter, ws, cand, 3)
    elif step == "mutation":
        from crucible.gates import mutation

        gates = [mutation.run(adapter, ws, cand, cfg)]
    elif step == "tamper":
        from crucible.gates import tamper

        gates = [
            tamper.run(
                adapter, ws, cand, cfg.gates.tamper["settle_seconds"], evasion=True
            )
        ]
    elif step == "mutation-full":
        return mutation_full(adapter, ws, cfg)
    elif step == "probe-logs":
        return probe_logs(adapter, ws, argv[1:])
    elif step == "harbor":
        from crucible.stages import harbor

        dirs = Dirs(out=WORK / "harbor-root")
        task = dirs.tasks / TASK_ID
        if task.exists():
            shutil.rmtree(task)
        shutil.copytree(EXAMPLE, task, ignore=shutil.ignore_patterns("README.md"))
        gates = harbor.run(dirs, [TASK_ID], runs=1)[TASK_ID]
        shutil.copytree(
            dirs.evidence / TASK_ID / "harbor", EVIDENCE / "harbor", dirs_exist_ok=True
        )
    else:
        print(__doc__)
        return 2
    _record(step, gates, ws, start)
    return 0 if all(g.passed for g in gates) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
