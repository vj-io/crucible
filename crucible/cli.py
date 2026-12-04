"""`python -m crucible <command>`: one subcommand per pipeline stage."""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import sys
from pathlib import Path

from crucible.config import Config, Dirs, load_config

# Command -> the module it needs; a missing module means "not built yet".
NEEDS = {
    "baseline": ["crucible.stages.baseline"],
    "plan": ["crucible.stages.plan"],
    "codemap": ["crucible.stages.codemap"],
    "forge": ["crucible.stages.forge"],
    "close": ["crucible.stages.forge"],
    "package": ["crucible.stages.package"],
    "harbor": ["crucible.stages.harbor"],
    "calibrate": ["crucible.stages.calibrate"],
    "report": ["crucible.stages.report"],
    "verify": ["crucible.stages.verify"],
    "audit": ["crucible.stages.audit"],
    "all": [
        "crucible.stages.baseline",
        "crucible.stages.plan",
        "crucible.stages.forge",
        "crucible.stages.calibrate",
        "crucible.stages.package",
        "crucible.stages.report",
    ],
}


def _missing(modules: list[str]) -> list[str]:
    return [m for m in modules if importlib.util.find_spec(m) is None]


def _stage(name: str):
    return importlib.import_module(f"crucible.stages.{name}")


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", help="adapter name (default: config `repo`)")
    common.add_argument(
        "--out",
        help="output root for work/, tasks/, evidence/ ... (default: repo root)",
    )
    p = argparse.ArgumentParser(prog="crucible")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("baseline", parents=[common], help="build image, run suite")
    s.add_argument("--runs", type=int, default=3)
    s = sub.add_parser("plan", parents=[common], help="plan candidate slots")
    s.add_argument("--count", type=int, help="slots (default: config plan_count)")
    sub.add_parser("codemap", parents=[common], help="build and summarise the code map")
    s = sub.add_parser("forge", parents=[common], help="setter, gates, attacks, repair")
    s.add_argument("--candidate", help="only this candidate id or slot id")
    s = sub.add_parser(
        "close", parents=[common], help="closing round on finished candidates"
    )
    s.add_argument("--candidate", help="only these candidate or slot ids (comma list)")
    s = sub.add_parser("package", parents=[common], help="write Harbor packages")
    s.add_argument("--candidate", help="only this candidate id")
    s = sub.add_parser("harbor", parents=[common], help="harbor lint, nop, oracle")
    s.add_argument("--task", help="only this task id")
    s.add_argument("--runs", type=int, help="runs per agent (default: config)")
    sub.add_parser("calibrate", parents=[common], help="agent solve rates")
    s = sub.add_parser("report", parents=[common], help="certificates and dashboard")
    s.add_argument(
        "--compare", nargs=2, metavar=("A", "B"), help="compare two tasks/ trees"
    )
    s = sub.add_parser("verify", parents=[common], help="re-run every gate on tasks/")
    s.add_argument("--harbor", action="store_true", help="also run the Harbor matrix")
    sub.add_parser("audit", parents=[common], help="novelty against upstream HEAD")
    s = sub.add_parser("all", parents=[common], help="the whole pipeline")
    s.add_argument("--count", type=int, help="tasks to ship (default: config count)")
    s.add_argument("--no-harbor", action="store_true", help="skip the Harbor matrix")
    return p


def _print(obj: object) -> None:
    print(json.dumps(obj, indent=1, default=str))


def _plan(adapter, cfg: Config, dirs: Dirs, count: int | None) -> None:
    plan = _stage("plan")
    slots = plan.plan(adapter, cfg, count or cfg.plan_count, dirs)
    for s in slots:
        print(
            f"{s.id}  {s.subsystem:<17} {s.change_kind:<17} {s.depth:<13} {s.size:<6} {s.idea.split(':')[0]}"
        )
    raw = json.loads((dirs.work / "plan.json").read_text())
    _print({"plan_check": raw["plan_check"]})


def _forge(adapter, cfg: Config, dirs: Dirs, only: str | None) -> int:
    if not (dirs.work / "plan.json").exists():
        print(
            f"crucible forge: no {dirs.work / 'plan.json'}; run `crucible plan` first"
        )
        return 1
    try:
        cands = _stage("forge").forge(adapter, cfg, dirs, only=only)
    except KeyError as e:
        print(f"crucible forge: {e.args[0]}")
        return 1
    for c in cands:
        why = f"  {c.reject_gate}: {c.reject_reason}" if c.status == "rejected" else ""
        print(
            f"{c.id:<40} {c.status:<9} repairs={len(c.repairs)} calls={len(c.ledger_keys)}{why}"
        )
    return 0


def _calibrate(adapter, cfg: Config, dirs: Dirs) -> None:
    summary = _stage("calibrate").calibrate(adapter, cfg, dirs)
    for tid, t in summary["tasks"].items():
        per = " ".join(f"{m}={v['rate']}" for m, v in t["per_model"].items())
        print(
            f"{tid:<40} {t['overall']['rate']:<6} {t['difficulty']:<8} {per}"
            + (f" excluded={t['excluded']}" if t["excluded"] else "")
        )


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    missing = _missing(NEEDS[args.cmd])
    if missing:
        print(f"crucible {args.cmd}: not built yet (missing {', '.join(missing)})")
        return 2
    cfg = load_config()
    if args.repo:
        cfg = cfg.model_copy(update={"repo": args.repo})
    dirs = Dirs(out=Path(args.out).resolve()) if args.out else Dirs()

    def adapter():
        from crucible.adapters import get_adapter

        return get_adapter(cfg.repo)

    if args.cmd == "baseline":
        _print(_stage("baseline").run(adapter(), dirs, runs=args.runs))
    elif args.cmd == "plan":
        _plan(adapter(), cfg, dirs, args.count)
    elif args.cmd == "codemap":
        cm = _stage("codemap")
        _print(cm.summary(cm.build(adapter(), dirs)))
    elif args.cmd == "forge":
        return _forge(adapter(), cfg, dirs, args.candidate)
    elif args.cmd == "close":
        for c in _stage("forge").close(adapter(), cfg, dirs, args.candidate):
            why = (
                f"  {c.reject_gate}: {c.reject_reason}"
                if c.status == "rejected"
                else ""
            )
            print(f"{c.id:<40} {c.status:<9} repairs={len(c.repairs)}{why}")
    elif args.cmd == "package":
        ids = [args.candidate] if args.candidate else None
        a = adapter()
        for p in _stage("package").package(a, cfg, dirs, ids):
            print(p)
        if ids is None:  # set gates only make sense on the whole set
            for g in _stage("package").set_gates(a, cfg, dirs):
                print(f"{g.gate}: {'pass' if g.passed else 'FAIL'} {g.metrics}")
    elif args.cmd == "harbor":
        ids = [args.task] if args.task else None
        results = _stage("harbor").run(dirs, ids, args.runs or cfg.harbor.runs)
        bad = [t for t, gates in results.items() if not all(g.passed for g in gates)]
        for t, gates in results.items():
            print(
                t, " ".join(f"{g.gate}={'pass' if g.passed else 'FAIL'}" for g in gates)
            )
        return 1 if bad else 0
    elif args.cmd == "calibrate":
        _calibrate(adapter(), cfg, dirs)
    elif args.cmd == "report":
        if args.compare:
            from crucible.stages.replay_compare import replay_compare

            return replay_compare(Path(args.compare[0]), Path(args.compare[1]))
        _print(_stage("report").report(dirs, cfg))
    elif args.cmd == "verify":
        return _stage("verify").verify(dirs, harbor=args.harbor, cfg=cfg)
    elif args.cmd == "all":
        if args.count:
            cfg = cfg.model_copy(update={"count": args.count})
        a = adapter()
        _print(_stage("baseline").run(a, dirs, runs=3))
        _plan(a, cfg, dirs, None)
        if _forge(a, cfg, dirs, None):
            return 1
        if cfg.calibration.enabled:  # after forge, before package writes it
            _calibrate(a, cfg, dirs)
        for p in _stage("package").package(a, cfg, dirs, None):
            print(p)
        for g in _stage("package").set_gates(a, cfg, dirs):
            print(f"{g.gate}: {'pass' if g.passed else 'FAIL'} {g.metrics}")
        if not args.no_harbor:
            if _missing(["crucible.stages.harbor"]):
                print("crucible all: harbor stage not built yet")
                return 2
            _stage("harbor").run(dirs, None, cfg.harbor.runs)
        _print(_stage("report").report(dirs, cfg))
    else:  # audit: the stage exists but has no CLI wiring yet
        print(f"crucible {args.cmd}: not built yet")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
