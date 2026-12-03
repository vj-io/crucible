#!/usr/bin/env python3
"""Regenerate the number blocks of README.md and TECHNICAL.md.

A block looks like

    <!-- crucible:numbers:start NAME -->
    ...generated...
    <!-- crucible:numbers:end -->

NAME is one of BLOCKS (no name means "headline"). Every value comes from
evidence/, tasks/*/certificate.json or config/crucible.yaml, never from the
text of the docs (CLAUDE.md rule 3). A value that does not exist yet renders
as "not measured yet".

    python tools/sync_docs.py            # rewrite stale blocks
    python tools/sync_docs.py --check    # exit 1 if any block is stale
    python tools/sync_docs.py --root DIR # use another tree (tests)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

NM = "not measured yet"
DOCS = ("README.md", "TECHNICAL.md")
START = re.compile(r"<!-- crucible:numbers:start(?: (\w+))? -->")
END = "<!-- crucible:numbers:end -->"
BLOCK = re.compile(
    r"(<!-- crucible:numbers:start(?: (\w+))? -->\n)(.*?)(<!-- crucible:numbers:end -->)",
    re.S,
)

HEADLINE_LABELS = [
    ("tasks_shipped", "Tasks shipped"),
    ("candidates_rejected", "Candidates rejected"),
    ("harbor_as_expected", "Tasks with nop 0.0 and oracle 1.0 in all Harbor runs"),
    ("wrong_patches_tried", "Wrong patches tried (repairs saw them; not held out)"),
    ("highest_wrong_patch_reward", "Highest reward of any wrong patch"),
    ("mutation_score_range", "Mutation score"),
    ("tamper_probes_blocked", "Tamper probes blocked"),
    ("second_solutions_at_1_0", "Independent second solutions at reward 1.0"),
    ("agent_solve_rate", "Agent solve rate (calibration)"),
    ("model_calls", "Model calls"),
    ("model_call_seconds_per_shipped_task", "Model-call time per shipped task"),
    ("cost_usd_per_shipped_task", "Model cost per shipped task"),
]


def _json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def _cell(x) -> str:
    return NM if x is None or x == "" else str(x).replace("|", "\\|")


def _table(head: list[str], rows: list[list]) -> str:
    out = [
        "| " + " | ".join(head) + " |",
        "| " + " | ".join("---" for _ in head) + " |",
    ]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def _config(root: Path) -> dict:
    try:
        return yaml.safe_load((root / "config" / "crucible.yaml").read_text()) or {}
    except (OSError, yaml.YAMLError):
        return {}


# ------------------------------------------------------------------- blocks


def headline(root: Path) -> str:
    s = (_json(root / "evidence" / "summary.json") or {}).get("headline") or {}
    rows = []
    for key, label in HEADLINE_LABELS:
        disp = (s.get(key) or {}).get("display")
        rows.append([label, NM if disp in (None, "", "not measured") else disp])
    out = _table(["Measure", "Value"], rows)
    funnel = _json(root / "evidence" / "set" / "funnel.json")
    if isinstance(funnel, dict):
        per_gate = funnel.get("rejected_per_gate") or {}
        out += "\nRejected candidates by gate: " + (
            ", ".join(f"{g} ({len(v)})" for g, v in sorted(per_gate.items())) or "none"
        )
        out += f". Planned: {_cell(funnel.get('planned'))}.\n"
    else:
        out += f"\nRejected candidates by gate: {NM}.\n"
    return out


def _first_heading(path: Path) -> str | None:
    try:
        m = re.search(r"^#\s+(.+)$", path.read_text(), re.M)
    except OSError:
        return None
    return m.group(1).strip() if m else None


def tasks(root: Path) -> str:
    rows = []
    for d in sorted((root / "tasks").glob("*/")) if (root / "tasks").is_dir() else []:
        cert = _json(d / "certificate.json")
        if not isinstance(cert, dict):
            continue
        cand = _json(root / "evidence" / d.name / "candidate.json") or {}
        slot = cert.get("slot") or {}
        f2p = cand.get("fail_to_pass")
        if f2p is None:
            f2p = _json(d / "tests" / "fail_to_pass.json")
        rewards = [
            w["reward"]
            for w in cert.get("wrong_patches") or []
            if isinstance(w.get("reward"), int | float)
        ]
        reqs = cand.get("requirements")
        rows.append(
            [
                f"`{d.name}`",
                cand.get("title") or _first_heading(d / "instruction.md"),
                slot.get("subsystem"),
                slot.get("change_kind"),
                slot.get("depth"),
                len(reqs) if reqs is not None else None,
                len(f2p) if f2p is not None else None,
                f"{max(rewards):.2f}" if rewards else None,
            ]
        )
    head = [
        "Task",
        "Title",
        "Subsystem",
        "Change kind",
        "Depth",
        "Requirements",
        "Fail-to-pass tests",
        "Highest wrong-patch reward",
    ]
    return _table(head, rows) if rows else f"No tasks yet: {NM}.\n"


def config(root: Path) -> str:
    cfg = _config(root)
    repo = (cfg.get("repos") or {}).get(cfg.get("repo"), {})
    g = cfg.get("gates") or {}
    ps = g.get("patch_size") or {}
    pl = cfg.get("planner") or {}
    rows = [
        ["Repository", repo.get("url")],
        [
            "Pinned commit",
            f"`{repo.get('base_commit')}`" if repo.get("base_commit") else None,
        ],
        ["Release", repo.get("base_version")],
        ["Harbor", (cfg.get("harbor") or {}).get("version")],
        ["Harbor runs per agent", (cfg.get("harbor") or {}).get("runs")],
        [
            "Tasks to ship / candidates planned",
            f"{cfg.get('count')} / {cfg.get('plan_count')}",
        ],
        ["Seed", cfg.get("seed")],
        ["Determinism runs (G3)", g.get("determinism_runs")],
        [
            "Mutation: max mutants / minimum score (G7)",
            f"{(g.get('mutation') or {}).get('max_mutants')} / {(g.get('mutation') or {}).get('min_score')}",
        ],
        [
            "Breaker: minimum applying patches (G8)",
            (g.get("breaker") or {}).get("min_patches"),
        ],
        ["Tamper settle seconds (G9)", (g.get("tamper") or {}).get("settle_seconds")],
        [
            "Leak: longest shared line, characters (G11)",
            (g.get("leak") or {}).get("max_shared_line_chars"),
        ],
        ["Judge: minimum score of 5 (G12)", (g.get("judge") or {}).get("min_score")],
        [
            "Reference patch size, added lines (G14)",
            f"{ps.get('min_added_lines')} to {ps.get('max_added_lines')}",
        ],
        ["Planner: max tasks per subsystem", pl.get("max_tasks_per_subsystem")],
        ["Planner: min interacting tasks", pl.get("min_interacting_tasks")],
        ["Repair rounds", (cfg.get("budgets") or {}).get("repair_rounds")],
    ]
    return _table(["Fixed setting", "Value"], rows)


def baselines(root: Path) -> str:
    cfg = _config(root)
    rows = []
    for name, repo in (cfg.get("repos") or {}).items():
        if name == cfg.get("repo"):
            s = _json(root / "evidence" / "baseline" / "summary.json")
        else:
            # A repository with its own output root: its baseline there is
            # the one every later stage used.
            rel = Path("evidence") / f"baseline-{name}" / "summary.json"
            own = root / "portability" / name / rel
            s = _json(own if own.is_file() else root / rel)
        runs = (s or {}).get("runs")
        rows.append(
            [
                name,
                repo.get("language"),
                repo.get("base_version"),
                f"`{str(repo.get('base_commit'))[:12]}`",
                len(runs) if runs else None,
                (s or {}).get("stable_pass_count"),
                len((s or {}).get("flaky") or []) if s else None,
            ]
        )
    return _table(
        [
            "Adapter",
            "Language",
            "Release",
            "Commit",
            "Baseline runs",
            "Stable passing tests",
            "Flaky",
        ],
        rows,
    )


def portability(root: Path) -> str:
    """One row per repository that runs into its own output root
    (`portability/<name>/`), from that root's report summary."""
    cfg = _config(root)
    rows = []
    for name, repo in (cfg.get("repos") or {}).items():
        if name == cfg.get("repo"):
            continue
        h = (
            _json(root / "portability" / name / "evidence" / "summary.json") or {}
        ).get("headline") or {}
        cells = []
        for key in ("tasks_shipped", "candidates_rejected", "harbor_as_expected"):
            disp = (h.get(key) or {}).get("display")
            cells.append(NM if disp in (None, "", "not measured") else disp)
        rows.append([name, repo.get("language"), *cells, f"`portability/{name}/`"])
    return _table(
        [
            "Repository",
            "Language",
            "Tasks shipped",
            "Candidates rejected",
            "Tasks with nop 0.0 and oracle 1.0 in all Harbor runs",
            "Output root",
        ],
        rows,
    )


def ledger(root: Path) -> str:
    idx = _json(root / "evidence" / "ledger_index.json")
    if not isinstance(idx, dict):
        return f"Model calls: {NM}.\n"

    def row(k, v):
        return [
            k,
            v.get("calls"),
            v.get("input_tokens"),
            v.get("output_tokens"),
            None if v.get("seconds") is None else f"{v['seconds']:.0f}",
        ]

    out = ""
    for title, key in (("Agent", "per_agent"), ("Model", "per_model")):
        out += (
            _table(
                [title, "Calls", "Input tokens", "Output tokens", "Seconds"],
                [row(k, v) for k, v in (idx.get(key) or {}).items()],
            )
            + "\n"
        )
    return out.rstrip("\n") + "\n"


def declared(root: Path) -> str:
    """Should gates a shipped task failed, as its certificate records them."""
    rows = []
    for d in sorted((root / "tasks").glob("*/")) if (root / "tasks").is_dir() else []:
        cert = _json(d / "certificate.json")
        if not isinstance(cert, dict):
            continue
        for g in cert.get("gates") or []:
            if g.get("passed") is False and g.get("priority") == "should":
                m = g.get("metrics") or {}
                detail = m.get("reasons") or ", ".join(
                    f"{k} {v}" for k, v in m.items() if isinstance(v, int | float)
                )
                rows.append([f"`{d.name}`", g.get("gate"), detail])
    if not rows:
        return "No shipped task failed a Should gate.\n"
    return _table(["Task", "Should gate failed", "Recorded result"], rows)


def verify_block(root: Path) -> str:
    """The last `make verify` run, from evidence/verify.json."""
    rec = _json(root / "evidence" / "verify.json")
    if not isinstance(rec, dict) or not rec.get("tasks"):
        return f"`make verify`: {NM}.\n"
    cols = list(next(iter(rec["tasks"].values())).get("checks", {}))
    rows = [
        [f"`{t}`"] + [((r.get("checks") or {}).get(c) or {}).get("cell") for c in cols]
        for t, r in sorted(rec["tasks"].items())
    ]
    sets = ", ".join(f"{k} {v.get('cell')}" for k, v in (rec.get("set") or {}).items())
    out = _table(["Task", *cols], rows)
    out += (
        f"\nSet: {sets or NM}. Result: {'PASS' if rec.get('passed') else 'FAIL'}"
        f" ({rec.get('generated_at', NM)}).\n"
    )
    return out


BLOCKS = {
    "headline": headline,
    "verify": verify_block,
    "tasks": tasks,
    "declared": declared,
    "config": config,
    "baselines": baselines,
    "portability": portability,
    "ledger": ledger,
}


# --------------------------------------------------------------------- sync


def sync_text(text: str, root: Path) -> tuple[str, list[str]]:
    """Return the text with every block regenerated, and a list of problems."""
    problems: list[str] = []
    n_start = len(START.findall(text))
    n_end = text.count(END)
    if n_start != n_end:
        problems.append(f"{n_start} start markers but {n_end} end markers")

    def sub(m: re.Match) -> str:
        name = m.group(2) or "headline"
        if name not in BLOCKS:
            problems.append(f"unknown block {name!r}")
            return m.group(0)
        body = BLOCKS[name](root)
        return m.group(1) + body + m.group(4)

    return BLOCK.sub(sub, text), problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if a block is stale")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    args = ap.parse_args(argv)
    bad = 0
    for doc in DOCS:
        f = args.root / doc
        if not f.exists():
            print(f"{doc}: missing")
            bad = 1
            continue
        old = f.read_text()
        new, problems = sync_text(old, args.root)
        for p in problems:
            print(f"{doc}: {p}")
        if problems:
            bad = 1
        if new != old:
            if args.check:
                print(f"{doc}: stale")
                bad = 1
            else:
                f.write_text(new)
                print(f"{doc}: updated")
        else:
            print(f"{doc}: current")
    return bad


if __name__ == "__main__":
    sys.exit(main())
