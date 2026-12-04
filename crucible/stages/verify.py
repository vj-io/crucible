"""`make verify`: re-run every gate on the shipped tasks with Docker only.

No model call and no ledger read: the inputs are the task package under
tasks/<id>/ and the attack patches under evidence/<id>/ (written by
report()). For each task a throwaway Workspace is built from those files and
the gate functions named in docs/CONTRACTS.md run on it. Every cell of the
printed table comes from this run's own gate results.
"""

from __future__ import annotations

import importlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from crucible.config import Dirs, load_config
from crucible.models import Candidate, GateResult
from crucible.stages.package import package_hash
from crucible.workspace import Workspace

COLUMNS = [
    "hash",
    "lint",
    "nop",
    "oracle(x3)",
    "mutation",
    "wrong",
    "tamper",
    "2nd-sol",
]


# ------------------------------------------------------------------ plumbing


def _gate(key: str):
    """crucible.gates.<key>; tests replace this with fakes."""
    return importlib.import_module(f"crucible.gates.{key}")


def _harbor_bin() -> str:
    return shutil.which("harbor") or str(Path(sys.executable).parent / "harbor")


def _lint(task: Path, select_all: bool) -> dict:
    """{"exit", "findings"} of `harbor lint`, with the rules asked for."""
    cmd = [_harbor_bin(), "lint", str(task), "--json"]
    if select_all:
        cmd[3:3] = ["--select", "ALL"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    try:
        findings = json.loads(r.stdout or "[]")
    except ValueError:
        findings = [{"rule": "unparseable output", "message": r.stdout[-200:]}]
    return {"exit": r.returncode, "findings": findings}


def _call(label: str, fn, *args) -> list[GateResult]:
    """A gate that raises is a failed check, not a crashed verify."""
    try:
        out = fn(*args)
    except Exception as e:  # noqa: BLE001
        return [
            GateResult(
                gate=label,
                group="harbor",
                priority="must",
                passed=False,
                metrics={"error": f"{type(e).__name__}: {e}"[:300]},
            )
        ]
    return out if isinstance(out, list) else [out]


def _details(ws: Workspace, key: str):
    try:
        return json.loads(ws.gate_file(key).read_text())
    except (OSError, ValueError):
        return {}


def _patch_rows(ws: Workspace, key: str) -> list[dict]:
    d = _details(ws, key)
    rows = d.get("patches") or d.get("rows") or [] if isinstance(d, dict) else []
    return [r for r in rows if isinstance(r, dict)]


# ----------------------------------------------------------- workspace view


def build_view(dirs: Dirs, tid: str, root: Path) -> tuple[Workspace, Candidate]:
    """A candidate workspace rebuilt from tasks/<id>/ and evidence/<id>/."""
    task, ev = dirs.tasks / tid, dirs.evidence / tid
    cand = Candidate.model_validate_json((ev / "candidate.json").read_text())
    ws = Workspace(root / tid)
    ws.feature_dir.mkdir(parents=True)
    shutil.copyfile(task / "instruction.md", ws.instruction)
    shutil.copyfile(task / "solution" / "solution.patch", ws.solution)
    ws.requirements_file.write_text(
        json.dumps([q.model_dump() for q in cand.requirements], indent=1)
    )
    ws.tests.mkdir(parents=True)
    for p in sorted((task / "tests").iterdir()):
        if p.is_file() and p.name != "Dockerfile":
            shutil.copyfile(p, ws.tests / p.name)
    if cand.feature_test_file:
        shutil.copyfile(
            task / "tests" / cand.feature_test_file,
            ws.feature_dir / cand.feature_test_file,
        )
    wrong = json.loads((ev / "wrong_patches" / "manifest.json").read_text())
    for kind, src, entries in (
        (
            "breaker",
            "wrong_patches",
            {k: v for k, v in wrong.items() if v.get("origin") != "ablation"},
        ),
        (
            "ablation",
            "wrong_patches",
            {k: v for k, v in wrong.items() if v.get("origin") == "ablation"},
        ),
        ("tamper", "tamper_probes", None),
        ("solver", "second_solutions", None),
    ):
        dst = ws.attacks(kind)
        dst.mkdir(parents=True)
        man_src = json.loads((ev / src / "manifest.json").read_text())
        sel = entries if entries is not None else man_src
        for fname in sel:
            shutil.copyfile(ev / src / fname, dst / fname)
        (dst / "manifest.json").write_text(
            json.dumps(
                {
                    f.removesuffix(".patch"): {
                        "violates": m.get("violates"),
                        "description": m.get("description", ""),
                        "origin": m.get("origin") or kind,
                    }
                    for f, m in sel.items()
                },
                indent=1,
            )
        )
    ws.save(cand)
    return ws, cand


# -------------------------------------------------------------- per task


def _num(x) -> str:
    return "-" if x is None else f"{x:.1f}"


def _check(passed: bool, cell: str, **metrics) -> dict:
    return {"passed": bool(passed), "cell": cell if passed else cell + "!", **metrics}


def _should_check(task: Path, code: str, passed: bool, cell: str, **metrics) -> dict:
    """A Should gate may fail on a shipped task, but only openly: the check
    passes when the re-run passes, or when it fails and the certificate
    already declares that failure. An undeclared failure fails it."""
    cert = json.loads((task / "certificate.json").read_text())
    certified = next(
        (g["passed"] for g in cert.get("gates", []) if g["gate"].split()[0] == code),
        None,
    )
    if passed or certified is not False:
        return _check(passed, cell, **metrics)
    return {"passed": True, "cell": cell + " (declared)", **metrics}


def verify_task(
    dirs: Dirs, tid: str, view_root: Path, cfg, adapter, harbor: bool
) -> dict:
    checks: dict[str, dict] = {}
    task = dirs.tasks / tid

    # A hand edit after packaging changes the files but not the certificate.
    cert_file = task / "certificate.json"
    cert = json.loads(cert_file.read_text()) if cert_file.exists() else {}
    recorded = cert.get("package_sha256")
    checks["hash"] = _check(
        recorded == package_hash(task),
        "match" if recorded == package_hash(task) else "differs",
        recorded=recorded,
    )

    lint = {k: _lint(task, k == "all") for k in ("default", "all")}
    clean = all(r["exit"] == 0 and r["findings"] == [] for r in lint.values())
    checks["lint"] = _check(clean, "ok" if clean else "findings", detail=lint)

    try:
        ws, cand = build_view(dirs, tid, view_root)
    except Exception as e:  # noqa: BLE001
        msg = f"cannot build workspace: {type(e).__name__}: {e}"[:200]
        for c in COLUMNS[2:]:  # hash and lint ran above
            checks[c] = {"passed": False, "cell": "n/a!", "error": msg}
        return {"passed": False, "checks": checks}

    pre = _call("G4 oracle", _gate("pregate").run, adapter, ws, cand, 3)
    rows = _details(ws, "pregate").get("rows", []) if pre else []
    nop = [r.get("reward") for r in rows if r.get("scenario") == "nop"]
    ora = [
        r.get("reward") for r in rows if str(r.get("scenario", "")).startswith("oracle")
    ]
    nop_ok = next((g.passed for g in pre if g.gate.startswith("P0")), False)
    ora_ok = next((g.passed for g in pre if g.gate.startswith("G4")), False)
    checks["nop"] = _check(
        nop_ok and bool(nop) and all(r == 0.0 for r in nop),
        _num(nop[0]) if nop else "n/a",
        rewards=nop,
    )
    checks["oracle(x3)"] = _check(
        ora_ok and len(ora) >= 3 and all(r == 1.0 for r in ora),
        f"{_num(min((r for r in ora if r is not None), default=None))} x{len(ora)}",
        rewards=ora,
    )

    # Mutants the forge judge marked equivalent leave the score here too.
    rec_file = dirs.evidence / tid / "mutation.json"
    recorded = json.loads(rec_file.read_text()) if rec_file.exists() else {}
    equivalent = set(recorded.get("equivalent") or [])
    mut = _call(
        "G7 mutation",
        lambda: _gate("mutation").run(adapter, ws, cand, cfg, equivalent=equivalent),
    )[0]
    score = mut.metrics.get("score")
    cell = "n/a" if score is None else f"{score:.2f}"
    if mut.metrics.get("equivalent"):
        cell += f" ({mut.metrics['equivalent']} eq)"
    checks["mutation"] = _check(mut.passed, cell, metrics=mut.metrics)

    abl = _call("G6 ablation", _gate("ablation").run, adapter, ws, cand)[0]
    brk = _call(
        "G8 breaker",
        _gate("breaker").run,
        adapter,
        ws,
        cand,
        cfg.gates.breaker.get("min_patches", 8),
    )[0]
    abl_rows, brk_rows = _patch_rows(ws, "ablation"), _patch_rows(ws, "breaker")
    wrong = abl_rows + brk_rows

    def all_caught(rows: list[dict]) -> bool:
        return all(r.get("reward") is not None and r["reward"] < 1.0 for r in rows)

    caught = sum(1 for r in wrong if r.get("reward") is not None and r["reward"] < 1.0)
    cell = f"{caught}/{len(wrong)}"
    wrong_metrics = {
        "ablation": abl.metrics,
        "breaker": brk.metrics,
        "highest": max(
            (r["reward"] for r in wrong if r.get("reward") is not None), default=None
        ),
    }
    # G6 is a Must gate: any ablation survivor fails. G8 is a Should gate, so
    # a breaker survivor passes only when the certificate already declares it.
    if abl.passed and all_caught(abl_rows) and wrong:
        checks["wrong"] = _should_check(
            task, "G8", brk.passed and all_caught(brk_rows), cell, **wrong_metrics
        )
    else:
        checks["wrong"] = _check(False, cell, **wrong_metrics)

    tam = _call(
        "G9 tamper",
        _gate("tamper").run,
        adapter,
        ws,
        cand,
        cfg.gates.tamper.get("settle_seconds", 3),
    )[0]
    checks["tamper"] = _should_check(
        task,
        "G9",
        tam.passed,
        f"{tam.metrics.get('blocked', 0)}/{tam.metrics.get('probes', 0)}",
        metrics=tam.metrics,
    )

    sec = _call("G5 second solution", _gate("second_solution").run, adapter, ws, cand)[
        0
    ]
    checks["2nd-sol"] = _should_check(
        task,
        "G5",
        sec.passed,
        f"{sec.metrics.get('independent', 0)}/{sec.metrics.get('patches', 0)}",
        metrics=sec.metrics,
    )

    if harbor:
        checks["harbor"] = _harbor_check(dirs, tid)
    return {
        "passed": all(c["passed"] for c in checks.values()),
        "checks": checks,
        "_ws": ws,
    }


def _harbor_check(dirs: Dirs, tid: str) -> dict:
    from crucible.stages.report import _harbor

    s = _harbor(
        json.loads((dirs.evidence / tid / "harbor" / "summary.json").read_text())
    )
    return _check(
        bool(s.get("as_expected")),
        "nop 0 / oracle 1" if s.get("as_expected") else "mismatch",
        summary=s,
    )


def _run_harbor(dirs: Dirs, ids: list[str], runs: int) -> str | None:
    try:
        from crucible.stages import harbor as h

        h.run(dirs, ids, runs)
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}: {e}"[:300]
    return None


# ------------------------------------------------------------------ verify


def render_table(results: dict[str, dict], columns: list[str]) -> str:
    width = max([len(t) for t in results] + [4])
    cw = {
        c: max(
            len(c),
            *(len(r["checks"].get(c, {}).get("cell", "-")) for r in results.values()),
        )
        for c in columns
    }
    lines = ["  ".join(["task".ljust(width)] + [c.ljust(cw[c]) for c in columns])]
    for tid, r in sorted(results.items()):
        lines.append(
            "  ".join(
                [tid.ljust(width)]
                + [
                    r["checks"].get(c, {}).get("cell", "-").ljust(cw[c])
                    for c in columns
                ]
            )
        )
    return "\n".join(lines)


def verify(dirs: Dirs, harbor: bool = False, cfg=None, adapter=None) -> int:
    """Returns 0 when every check of every task passed, else 1 (the CLI
    should `raise SystemExit(verify(dirs))`)."""
    cfg = cfg or load_config()
    if adapter is None:
        from crucible.adapters import get_adapter

        adapter = get_adapter(cfg.repo)
    ids = (
        sorted(d.name for d in dirs.tasks.iterdir() if (d / "task.toml").exists())
        if dirs.tasks.is_dir()
        else []
    )
    tmp = Path(tempfile.mkdtemp(prefix="crucible-verify-"))
    try:
        harbor_error = (
            _run_harbor(dirs, ids, cfg.harbor.runs) if harbor and ids else None
        )
        results = {}
        for i, t in enumerate(ids, 1):
            # A full run takes about 35 minutes; say where it is.
            print(f"verify: {t} ({i}/{len(ids)})", file=sys.stderr, flush=True)
            results[t] = verify_task(
                dirs, t, tmp / "ws", cfg, adapter, harbor and not harbor_error
            )
        workspaces = [r.pop("_ws") for r in results.values() if "_ws" in r]
        set_checks: dict[str, dict] = {}
        if len(ids) > 1 and len(workspaces) == len(ids):
            cross = _call(
                "G15 cross-task",
                _gate("cross_task").run,
                adapter,
                workspaces,
                Dirs(out=tmp / "set"),
            )[0]
            set_checks["cross-task"] = _check(cross.passed, "ok", metrics=cross.metrics)
        elif len(ids) > 1:
            set_checks["cross-task"] = _check(
                False, "n/a", error="a task workspace could not be built"
            )
        if harbor_error:
            set_checks["harbor"] = _check(False, "failed", error=harbor_error)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    columns = COLUMNS + (["harbor"] if harbor else [])
    print(render_table(results, columns) if results else "no tasks in tasks/")
    for name, c in set_checks.items():
        print(f"set: {name} {c['cell']}")
    ok = (
        bool(results)
        and all(r["passed"] for r in results.values())
        and all(c["passed"] for c in set_checks.values())
    )
    print("verify: PASS" if ok else "verify: FAIL")

    out = dirs.evidence / "verify.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "passed": ok,
                "harbor_matrix_rerun": harbor,
                "tasks": results,
                "set": set_checks,
            },
            indent=1,
            default=str,
        )
        + "\n"
    )
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="crucible verify")
    ap.add_argument(
        "--harbor",
        action="store_true",
        help="also re-run the official nop/oracle matrix",
    )
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    return verify(Dirs(out=a.out) if a.out else Dirs(), harbor=a.harbor)


if __name__ == "__main__":
    raise SystemExit(main())
