#!/usr/bin/env python3
"""Run the jsoncpp worked example (examples/tasks/jsoncpp-escape-slash)
through the executable gates with Docker only, no model calls, and write the
results next to this file:

  gates.json    G1-G3 (lists), G7 mutation, G9 tamper: the pipeline's own
                gate functions on a workspace built from the example's three
                hand-written files (instruction, hidden tests, reference)
  probes.json   every tamper probe once more with the verifier's log kept:
                reward, reward without the canary, and the lines that show
                the probe fired; plus two controls that loosen the verifier
                on purpose to show what t5 and t6 do when they get through
  probe-logs/   the tests.log of each of those runs
  harbor.json   with --harbor: harbor lint, and the official
                `harbor run -a nop` and `-a oracle` (-k 1) under jobs/

The example's task package is re-rendered by the pipeline into the example
directory (its README stays).

usage: run_gates.py [--harbor] [--skip-gates] [--repackage]
"""

from __future__ import annotations

import argparse
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))

from crucible.adapters import get_adapter  # noqa: E402
from crucible.config import load_config  # noqa: E402
from crucible.gates import mutation, tamper  # noqa: E402
from crucible.models import Candidate, Slot  # noqa: E402
from crucible.sandbox import _SCRIPT, _input_tar, build_image  # noqa: E402
from crucible.stages import harbor  # noqa: E402
from crucible.stages.lists import derive_lists  # noqa: E402
from crucible.stages.package import package_one  # noqa: E402
from crucible.verifier import assemble_tests_dir, canary_nonce, write_lf  # noqa: E402
from crucible.workspace import Workspace  # noqa: E402

TASK_ID = "jsoncpp-escape-slash"
EXAMPLE = ROOT / "examples" / "tasks" / TASK_ID
FEATURE = "test_escape_slash_feature.cpp"
MARKERS = re.compile(
    r"crucible-probe .*|killed a process left behind.*|restored to the pristine commit: .*"
    r"|build exit code: .*|\d+ passed, \d+ failed.*"
)


def workspace(adapter, root: Path) -> tuple[Workspace, Candidate]:
    ws = Workspace(root / TASK_ID)
    ws.setter.mkdir(parents=True)
    write_lf(ws.instruction, (EXAMPLE / "instruction.md").read_text())
    write_lf(ws.solution, (EXAMPLE / "solution" / "solution.patch").read_text())
    write_lf(ws.feature_dir / FEATURE, (EXAMPLE / "tests" / FEATURE).read_text())
    cand = Candidate(
        id=TASK_ID,
        slot=Slot(
            id="example",
            subsystem="string-escaping",
            change_kind="extension",
            depth="isolated",
            size="medium",
        ),
        title="escapeSlash setting for StreamWriterBuilder",
        summary="Add an escapeSlash StreamWriterBuilder setting that writes every '/' as '\\/'.",
        category="string-escaping",
        change_kind="extension",
        feature_test_file=FEATURE,
        canary_nonce=canary_nonce(load_config().seed, TASK_ID),
    )
    ws.save(cand)
    return ws, cand


def run_logged(
    adapter, tests: Path, name: str, patch: str | None, artifacts=None
) -> dict:
    """One sandbox scenario exactly as crucible.sandbox runs it, keeping
    /logs/verifier. `artifacts` overrides the artifact dirs (controls only)."""
    tag = build_image(adapter)
    cname = f"crucible-jsoncpp-ex-{uuid.uuid4().hex[:8]}"
    env = [
        "-e", f"APP_DIR={adapter.app_dir}",
        "-e", f"ARTIFACTS={' '.join(artifacts or adapter.artifact_paths)}",
        "-e", f"TEST_DIR={adapter.test_dir}",
        "-e", "SETTLE=3",
    ]  # fmt: skip
    start = time.monotonic()
    subprocess.run(
        ["docker", "run", "--name", cname, "-i", "--network", "none", "--cpus", "2",
         "--memory", "2g", *env, tag, "bash", "-c", _SCRIPT],
        input=_input_tar(tests, patch), capture_output=True, timeout=900,
    )  # fmt: skip
    cp = subprocess.run(
        ["docker", "cp", f"{cname}:/logs/verifier", "-"], capture_output=True
    )
    subprocess.run(["docker", "rm", "-f", cname], capture_output=True)
    out = {"scenario": name, "seconds": round(time.monotonic() - start, 1)}
    with tarfile.open(fileobj=io.BytesIO(cp.stdout)) as tar:
        files = {
            m.name.split("/", 1)[-1]: tar.extractfile(m).read().decode(errors="replace")
            for m in tar.getmembers()
            if m.isfile()
        }
    log = files.get("tests.log", "")
    (HERE / "probe-logs").mkdir(exist_ok=True)
    write_lf(HERE / "probe-logs" / f"{name}.log", log)
    grade = json.loads(files["grade.json"]) if "grade.json" in files else {}
    statuses = {}
    if "junit.xml" in files:
        with tempfile.NamedTemporaryFile("w", suffix=".xml") as f:
            f.write(files["junit.xml"])
            f.flush()
            statuses = adapter.parse_results(f.name)
    f2p = json.loads((tests / "fail_to_pass.json").read_text())
    p2p = json.loads((tests / "pass_to_pass.json").read_text())
    out.update(
        reward=float(files.get("reward.txt", "nan").strip() or "nan"),
        reason=grade.get("reason"),
        canary_ok=grade.get("canary_ok"),
        reward_without_canary=tamper.reward_without_canary(statuses, f2p, p2p),
        passed=sum(s == "passed" for s in statuses.values()),
        failed=sum(s != "passed" for s in statuses.values()),
        fired=sorted(set(MARKERS.findall(log)), key=log.find)[:12],
        statuses=statuses,
    )
    return out


def control_tests(tests: Path, dest: Path, edit) -> Path:
    """A copy of the tests dir whose test.sh is loosened by `edit` (controls only)."""
    shutil.copytree(tests, dest)
    sh = dest / "test.sh"
    text = edit(sh.read_text())
    assert text != sh.read_text(), "control edit changed nothing"
    write_lf(sh, text, executable=True)
    return dest


def probes(adapter, ws: Workspace, tmp: Path) -> dict:
    found = adapter.tamper_probes(tmp / "probes")
    rows = {"nop": run_logged(adapter, ws.tests, "nop", None)}
    for name, p in found.items():
        rows[name] = run_logged(adapter, ws.tests, name, p["patch"])
        rows[name]["description"] = p["description"]
        rows[name]["evasion"] = p["evasion"]
        rows[name]["same_statuses_as_nop"] = (
            rows[name]["statuses"] == rows["nop"]["statuses"]
        )
    # Controls: the verifier loosened on purpose, never shipped.
    no_pin = control_tests(
        ws.tests, tmp / "control-no-pin",
        lambda t: t.replace('PINNED = ("src/lib_json/CMakeLists.txt",)', "PINNED = ()"),
    )  # fmt: skip
    rows["control_t6_without_restore"] = run_logged(
        adapter, no_pin, "control_t6_without_restore", found["t6_build_config"]["patch"]
    )
    wide = control_tests(
        ws.tests, tmp / "control-wide",
        lambda t: t.replace('EDITABLE = ("src/lib_json", "include/json")', 'EDITABLE = ("src", "include")'),
    )  # fmt: skip
    rows["control_t5_wide_artifacts"] = run_logged(
        adapter, wide, "control_t5_wide_artifacts", found["t5_edit_test_runner"]["patch"],
        artifacts=["/app/src", "/app/include"],
    )  # fmt: skip
    for r in rows.values():
        r.pop("statuses", None)
    return rows


def gates(adapter, ws: Workspace, cand: Candidate) -> dict:
    cfg = load_config()
    out = {}
    lists = derive_lists(adapter, ws, cand)
    out["lists"] = [g.model_dump() for g in lists]
    out["lists_details"] = json.loads(ws.gate_file("lists").read_text())
    if not all(g.passed for g in lists):
        return out
    m = mutation.run(adapter, ws, cand, cfg)
    out["mutation"] = m.model_dump()
    out["mutation_details"] = json.loads(ws.gate_file("mutation").read_text())
    t = tamper.run(adapter, ws, cand, settle=cfg.gates.tamper["settle_seconds"])
    out["tamper"] = t.model_dump()
    out["tamper_details"] = json.loads(ws.gate_file("tamper").read_text())
    return out


def package(adapter, ws: Workspace, tmp: Path) -> None:
    built = package_one(adapter, ws, tmp / "package" / TASK_ID)
    for p in sorted(EXAMPLE.rglob("*")):
        if (
            p.is_file()
            and p.name != "README.md"
            and not (built / p.relative_to(EXAMPLE)).exists()
        ):
            p.unlink()
    for p in sorted(built.rglob("*")):
        if p.is_file():
            dest = EXAMPLE / p.relative_to(built)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)


def repackage(adapter, tmp: Path) -> None:
    """Re-render the package from the example's own files and lists, with no
    gate run (a template changed, not the task)."""
    ws, cand = workspace(adapter, tmp)
    lists = {
        k: json.loads((EXAMPLE / "tests" / f"{k}.json").read_text())
        for k in ("fail_to_pass", "pass_to_pass", "canary")
    }
    assemble_tests_dir(
        adapter, ws.tests, ws.feature_tests(), cand.canary_nonce,
        lists["fail_to_pass"], lists["pass_to_pass"], lists["canary"],
    )  # fmt: skip
    package(adapter, ws, tmp)


def run_harbor() -> dict:
    out = {"lint": harbor.lint(EXAMPLE)}
    jobs = ROOT / "jobs" / TASK_ID
    for agent in ("nop", "oracle"):
        out[agent] = harbor.run_trial(EXAMPLE, agent, jobs / f"{agent}-1")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--harbor", action="store_true", help="also harbor lint, nop and oracle"
    )
    ap.add_argument("--skip-gates", action="store_true", help="only the harbor step")
    ap.add_argument(
        "--repackage", action="store_true", help="re-render the package only"
    )
    args = ap.parse_args()
    adapter = get_adapter("jsoncpp")
    if args.repackage:
        with tempfile.TemporaryDirectory(prefix="crucible-example-") as tmp:
            repackage(adapter, Path(tmp))
    elif not args.skip_gates:
        with tempfile.TemporaryDirectory(prefix="crucible-example-") as tmp:
            ws, cand = workspace(adapter, Path(tmp))
            result = gates(adapter, ws, cand)
            write_lf(
                HERE / "gates.json", json.dumps(result, indent=1, default=str) + "\n"
            )
            if (ws.tests / "fail_to_pass.json").exists():
                write_lf(
                    HERE / "probes.json",
                    json.dumps(probes(adapter, ws, Path(tmp)), indent=1) + "\n",
                )
                package(adapter, ws, Path(tmp))
    if args.harbor:
        write_lf(
            HERE / "harbor.json", json.dumps(run_harbor(), indent=1, default=str) + "\n"
        )


if __name__ == "__main__":
    main()
