"""The zod worked example (examples/tasks/zod-max-decimals) through the gates.

A regression fixture for the zod adapter, hand-written, not generated: the
instruction, the hidden tests and the reference patch are files in the
example; this module derives the rest with the pipeline's own stages and
records every result under portability/zod/evidence/example-zod-max-decimals/.

    python -m crucible.adapters.zod_example lists      # G1-G3, then the package files
    python -m crucible.adapters.zod_example pregate    # P0 nop, G4 oracle x3
    python -m crucible.adapters.zod_example mutation   # G7
    python -m crucible.adapters.zod_example tamper     # G9, evasion probes included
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
