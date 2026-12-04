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

# A row whose value is not measured leaves the headline table and is named
# in the `unmeasured` block (the limits text) instead.
HEADLINE_LABELS = [
    ("tasks_shipped", "Tasks shipped"),
    ("candidates_rejected", "Candidates rejected"),
    ("harbor_as_expected", "Tasks with nop 0.0 and oracle 1.0 in all Harbor runs"),
    ("wrong_patches_tried", "Wrong patches tried (repairs saw them; not held out)"),
    ("wrong_patches_at_1_0", "Wrong patches scoring 1.0 (same set, not held out)"),
    (
        "highest_wrong_patch_reward",
        "Highest reward of any wrong patch (below 1.0: a feature test failed)",
    ),
    ("mutation_score_range", "Mutation score"),
    ("tamper_probes_blocked", "Tamper probes blocked, forge gate G9"),
    ("tamper_probes_blocked_verify", "Tamper probes blocked, `make verify`"),
    ("second_solutions_at_1_0", "Independent second solutions at reward 1.0"),
    (
        "replay_identical",
        "Packages rebuilt byte-identical from the ledger, `make replay`",
    ),
    ("agent_solve_rate", "Agent solve rate (calibration)"),
    ("model_calls", "Model calls"),
    (
        "model_call_hours_per_shipped_task",
        "Model-call time per shipped task, summed over parallel calls",
    ),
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


def _headline(root: Path) -> dict:
    return (_json(root / "evidence" / "summary.json") or {}).get("headline") or {}


def _shown(item) -> str | None:
    """The display text of a summary item, or None when it is not measured."""
    disp = (item or {}).get("display")
    return None if disp in (None, "", "not measured") else disp


def headline(root: Path) -> str:
    s = _headline(root)
    rows = [
        [label, _shown(s.get(key))]
        for key, label in HEADLINE_LABELS
        if _shown(s.get(key))
    ]
    out = _table(["Measure", "Value"], rows) if rows else f"Headline values: {NM}.\n"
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


def unmeasured(root: Path) -> str:
    """The headline measures with no value in evidence/summary.json."""
    s = _headline(root)
    missing = [label for key, label in HEADLINE_LABELS if not _shown(s.get(key))]
    if not missing:
        return "Every headline measure has a value.\n"
    return "Not measured in this run: " + "; ".join(missing) + ".\n"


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
        # G5: the blind solver's best attempt, the one difficulty data point.
        solved = [
            s
            for s in cert.get("second_solutions") or []
            if isinstance(s.get("reward"), int | float)
        ]
        best = max(solved, key=lambda s: s["reward"]) if solved else None
        cal = cert.get("calibration") or {}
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
                f"{best['reward']:.2f} ({best.get('model')})" if best else None,
                f"{cert.get('difficulty')} ({cal['overall']})"
                if cal.get("overall")
                else None,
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
        "Blind solver reward, G5",
        "Difficulty, measured (attempts at 1.0)",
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


PORTABILITY_ROWS = [
    ("tasks_shipped", "Tasks shipped"),
    ("candidates_rejected", "Candidates rejected"),
    ("harbor_as_expected", "Tasks with nop 0.0 and oracle 1.0 in all Harbor runs"),
    ("wrong_patches_tried", "Wrong patches tried"),
    ("highest_wrong_patch_reward", "Highest wrong-patch reward"),
    ("tamper_probes_blocked", "Tamper probes blocked, G9"),
    ("second_solutions_at_1_0", "Second solutions at 1.0"),
]


def _other_repos(root: Path) -> list[tuple[str, dict, dict]]:
    """(name, config block, headline) per repository with its own output root
    (`portability/<name>/`), the one with most shipped tasks first."""
    cfg = _config(root)
    out = []
    for name, repo in (cfg.get("repos") or {}).items():
        if name == cfg.get("repo"):
            continue
        h = (
            _json(root / "portability" / name / "evidence" / "summary.json") or {}
        ).get("headline") or {}
        out.append((name, repo, h))
    shipped = lambda r: (r[2].get("tasks_shipped") or {}).get("value") or 0  # noqa: E731
    return sorted(out, key=shipped, reverse=True)


def portability(root: Path) -> str:
    """One column per repository that runs into its own output root, from
    that root's report summary, with a link to its dashboard."""
    repos = _other_repos(root)
    if not repos:
        return f"Other repositories: {NM}.\n"
    dash = {n: Path("portability") / n / "report" / "index.html" for n, _, _ in repos}
    rows = [["Language", *(r.get("language") for _, r, _ in repos)]]
    rows += [
        [label, *(_shown(h.get(key)) for _, _, h in repos)]
        for key, label in PORTABILITY_ROWS
    ]
    rows.append(
        [
            "Dashboard",
            *(
                f"[{n} dashboard]({dash[n].as_posix()})"
                if (root / dash[n]).is_file()
                else None
                for n, _, _ in repos
            ),
        ]
    )
    rows.append(["Output root", *(f"`portability/{n}/`" for n, _, _ in repos)])
    return _table(["Measure", *(n for n, _, _ in repos)], rows)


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


def _declared_rows(tasks_dir: Path) -> list[list]:
    """Should gates a shipped task failed, as its certificate records them."""
    rows = []
    for d in sorted(tasks_dir.glob("*/")) if tasks_dir.is_dir() else []:
        cert = _json(d / "certificate.json")
        if not isinstance(cert, dict):
            continue
        for g in cert.get("gates") or []:
            if g.get("passed") is False and g.get("priority") == "should":
                m = g.get("metrics") or {}
                detail = m.get("reasons") or ", ".join(
                    f"{k} {v}" for k, v in m.items() if isinstance(v, int | float)
                )
                if str(g.get("gate")).startswith("G8"):  # name the survivors
                    names = [
                        f"`{w.get('name')}`"
                        for w in cert.get("wrong_patches") or []
                        if isinstance(w.get("reward"), int | float)
                        and w["reward"] >= 1.0
                    ]
                    if names:
                        detail += "; scoring 1.0: " + ", ".join(names)
                rows.append([f"`{d.name}`", g.get("gate"), detail])
    return rows


def declared(root: Path) -> str:
    rows = _declared_rows(root / "tasks")
    if not rows:
        return "No shipped task failed a Should gate.\n"
    return _table(["Task", "Should gate failed", "Recorded result"], rows)


def declared_portability(root: Path) -> str:
    """The same, for the tasks in each `portability/<name>/tasks/`."""
    rows = [
        r
        for name, _, _ in _other_repos(root)
        for r in _declared_rows(root / "portability" / name / "tasks")
    ]
    if not rows:
        return "No task in an output root failed a Should gate.\n"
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
    rerun = rec.get("harbor_matrix_rerun")
    if rerun is not None:
        out += (
            "Official Harbor runs re-run in this run (`ARGS=--harbor`): "
            + ("yes" if rerun else "no")
            + ".\n"
        )
    return out


def _rubric(root: Path) -> list[tuple[str, str]]:
    """(criterion, weight) from the Judging table of OFFICIAL_REQUIREMENTS.md."""
    try:
        text = (root / "docs" / "OFFICIAL_REQUIREMENTS.md").read_text()
    except OSError:
        return []
    section = text.partition("\n## Judging")[2].partition("\n## ")[0]
    return re.findall(r"^\| ([^|]+?) \| (\d+%) \|", section, re.M)


def _anchor(heading: str) -> str:
    """GitHub's anchor for a heading."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).strip().replace(" ", "-")


def criteria(root: Path) -> str:
    """One row per judging criterion: the claim with its numbers, the evidence
    and the command that re-checks it. The name links to README's longer
    section for it, headed "<criterion> (<weight>)"."""
    s = _headline(root)
    v = lambda key: _shown(s.get(key)) or NM  # noqa: E731
    certs = [
        c
        for d in sorted((root / "tasks").glob("*/"))
        if isinstance(c := _json(d / "certificate.json"), dict)
    ]
    edits = sum(
        len((c.get("provenance") or {}).get("human_edits") or []) for c in certs
    )
    var = _json(root / "evidence" / "set" / "variation.json") or {}
    cov = var.get("slot_coverage") or {}
    cross = (
        (_json(root / "evidence" / "verify.json") or {})
        .get("set", {})
        .get("cross-task")
        or {}
    ).get("metrics") or {}
    others = "; ".join(
        f"{name} {_shown(h.get('tasks_shipped')) or NM}"
        for name, _, h in _other_repos(root)
    )
    claims = {
        "Working Implementation": (
            f"Tasks shipped: {v('tasks_shipped')}, manual edits: "
            f"{edits if certs else NM}. Tasks with nop 0.0 and oracle 1.0 in all"
            f" Harbor runs: {v('harbor_as_expected')}",
            "`evidence/<task>/harbor/summary.json`, `evidence/verify.json`",
            "`make verify ARGS=--harbor`",
        ),
        "Accuracy & Validation": (
            f"Wrong patches scoring 1.0: {v('wrong_patches_at_1_0')} (repairs saw"
            f" them). Mutation score {v('mutation_score_range')}. Tamper probes"
            f" blocked in `make verify`: {v('tamper_probes_blocked_verify')}",
            "`evidence/<task>/wrong_patches/`, `mutation.json`, `tamper_probes/`",
            "`make verify`",
        ),
        "Meaningful Variation": (
            f"Subsystems: {len(cov.get('subsystems') or []) or NM}, change kinds:"
            f" {len(cov.get('change_kinds') or []) or NM}. Solutions passing another"
            f" task's feature tests: {cross.get('violations', NM)} of"
            f" {cross.get('pairs', NM)} pairings",
            "`evidence/set/variation.json`, `evidence/set/cross_task.json`",
            "`make verify` (cross-task check)",
        ),
        "Originality & Engineering": (
            "The factory attacks its own tasks: requirement ablation, mutants, a"
            " breaker agent, tamper probes, a blind solver. Packages rebuilt"
            f" byte-identical from the ledger: {v('replay_identical')}",
            "`evidence/replay.json`, `evidence/<task>/`",
            "`make replay`",
        ),
        "Practical Impact & Clarity": (
            f"The same gates on other repositories, tasks shipped: {others or NM}."
            " Run numbers in this file are generated from `evidence/`, and CI"
            " checks that they match",
            "`portability/<repo>/evidence/summary.json`",
            "`python tools/sync_docs.py --check`",
        ),
    }
    rows = []
    for name, weight in _rubric(root):
        claim, evidence, command = claims.get(name, (None, None, None))
        rows.append(
            [
                f"[{name}](#{_anchor(f'{name} ({weight})')})",
                weight,
                claim,
                evidence,
                command,
            ]
        )
    if not rows:
        return f"Judging criteria: {NM}.\n"
    return _table(["Criterion", "Weight", "Claim", "Evidence", "Re-check"], rows)


BLOCKS = {
    "criteria": criteria,
    "unmeasured": unmeasured,
    "declared_portability": declared_portability,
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
