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
    (
        "list_cost_usd_per_shipped_task",
        "Model cost per shipped task at list price, rejected candidates included",
    ),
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


def _held_out(root: Path) -> str | None:
    """Attacks no repair saw, caught by the shipped tests (the last draft)."""
    rounds = (_json(root / "evidence" / "model_swap.json") or {}).get("rounds") or {}
    last = rounds[max(rounds)] if rounds else {}
    return _of(last["unseen_attacks"]) if "unseen_attacks" in last else None


def headline(root: Path) -> str:
    s = _headline(root)
    rows = [
        [label, _shown(s.get(key))]
        for key, label in HEADLINE_LABELS
        if _shown(s.get(key))
    ]
    if held := _held_out(root):
        rows.insert(0, ["Attacks no repair saw, caught by the shipped tests", held])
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
            "Tasks to ship at least (the brief asks for 5) / candidates planned",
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
    ("list_cost_usd_per_shipped_task", "Model cost per shipped task, list price"),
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

    cols = [("Calls", "calls"), ("Input tokens", "input_tokens")]
    cols += [("Output tokens", "output_tokens"), ("Seconds", "seconds")]
    out = ""
    for title, key in (("Agent", "per_agent"), ("Model", "per_model")):
        got = idx.get(key) or {}
        # A column the host never reported is left out: evidence/cost has it.
        use = [c for c in cols if any(v.get(c[1]) is not None for v in got.values())]
        rows = [
            [k, *(None if v.get(f) is None else f"{v[f]:.0f}" for _, f in use)]
            for k, v in got.items()
        ]
        out += _table([title, *(name for name, _ in use)], rows) + "\n"
    return out.rstrip("\n") + "\n"


def cost(root: Path) -> str:
    """List price by role and by token kind, one column per repository."""
    c = _json(root / "evidence" / "cost" / "cost.json")
    if not isinstance(c, dict):
        return f"List-price cost: {NM}.\n"
    lines = c["lines"]

    def usd(v):
        return f"${v:.2f}"

    def part(name, get):
        return [name, *(usd(get(v)) for v in lines.values())]

    roles = sorted(
        lines["click"]["by_agent"], key=lambda a: -lines["click"]["by_agent"][a]["usd"]
    )
    rows = [
        part(a, lambda v, a=a: v["by_agent"].get(a, {"usd": 0})["usd"]) for a in roles
    ]
    rows += [
        part("**All model calls**", lambda v: v["forge_usd"]),
        ["Tasks shipped", *(v["tasks_shipped"] for v in lines.values())],
        part("**Per shipped task**", lambda v: v["usd_per_shipped_task"]),
        [
            "Difficulty calibration (optional, not included above)",
            *(
                usd(v["calibration_usd"]) if v["calibration_usd"] else "not run"
                for v in lines.values()
            ),
        ],
    ]
    every = c["all_lines"]
    return (
        _table(["Role", *lines], rows)
        + f"\nAll three: {usd(every['forge_usd'])} for {every['tasks_shipped']} tasks, "
        f"{usd(every['usd_per_shipped_task'])} each. {c['what']} Prices: "
        f"{c['prices']['source']}, read {c['prices']['read_on']}.\n"
    )


ARMS = {"opus": "Opus 5.5", "sonnet": "Sonnet 5.5", "haiku": "Haiku 5.5"}
DRAFTS = {
    "v0": "First draft",
    "v1": "After repair 1",
    "v2": "After repair 2",
    "v3": "Shipped",
}


def _of(v: dict) -> str:
    return f"{v['caught']} of {v['of']} ({v['rate']:.0%})"


def drafts(root: Path) -> str:
    """The same attacks scored on every draft of the hidden tests."""
    m = _json(root / "evidence" / "model_swap.json")
    if not isinstance(m, dict):
        return f"Wrong patches rejected per draft: {NM}.\n"
    r, left = m["rounds"], m["still_accepted_by_shipped"]
    fooled, wrong = (
        r["v3"]["unseen_that_fooled_the_first_draft"],
        left["contradict_the_instruction"],
    )
    real = f"all {wrong}" if wrong == left["unseen_patches"] else wrong
    return (
        _table(
            [
                "Draft of the hidden tests",
                "Attacks no repair ever saw",
                "Attacks the repairs were shown",
            ],
            [
                [
                    name,
                    _of(r[v]["unseen_attacks"]) if v != "v0" else "aimed at this draft",
                    _of(r[v]["shown_attacks"]),
                ]
                for v, name in DRAFTS.items()
            ],
        )
        + "\nWrong patches rejected. An attacker can read and run the draft it attacks, "
        "so that draft's own share is low by construction. The last column ends at 100% "
        "by construction too: a task ships only when every patch shown to its repairs is "
        f"rejected.\n\n**{fooled['of']} of the unseen patches fooled the first draft. "
        f"{left['unseen_patches']} still fool the shipped tests.** Claude Sonnet 5.5, shown only "
        f"the instruction and the patch, judged {real} of those wrong, so they are gaps "
        "that remain in the shipped tests.\n"
    )


def models(root: Path) -> str:
    """The same two jobs on three models (experiments/model_swap)."""
    m = _json(root / "evidence" / "model_swap.json")
    if not isinstance(m, dict):
        return f"Model comparison: {NM}.\n"
    n = len(m["tasks"])
    b, r = m["breaker"], m["repair"]
    return (
        _table(
            [f"Attack job, {n} tasks", *(ARMS[a] for a in b)],
            [
                ["Wrong patches written", *(v["patches"] for v in b.values())],
                ["Confirmed holes found", *(v["confirmed"] for v in b.values())],
                ["Effort setting", *("/".join(v["effort"]) for v in b.values())],
                ["List price", *(f"${v['usd']:.2f}" for v in b.values())],
            ],
        )
        + "\n"
        + _table(
            [f"Repair job, {n} tasks", *(ARMS[a] for a in r)],
            [
                [
                    "Tasks whose repaired tests pass the basic checks",
                    *(f"{v['pregate_passed']} of {n}" for v in r.values()),
                ],
                ["Known holes closed", *(_of(v["known_holes"]) for v in r.values())],
                ["Unseen attacks caught", *(_of(v["unseen"]) for v in r.values())],
                ["Effort setting", *("/".join(v["effort"]) for v in r.values())],
                [
                    "Correct solutions still accepted",
                    *(
                        f"{v['correct_accepted']['accepted']} of {v['correct_accepted']['of']}"
                        for v in r.values()
                    ),
                ],
                ["List price", *(f"${v['usd']:.2f}" for v in r.values())],
            ],
        )
        + "\nA repaired test set that fails the basic checks (the correct solution must "
        "score 1.0) is credited with nothing. By the rule committed before the calls ran, the cheapest acceptable model is "
        + " and ".join(f"{ARMS[a]} for {role}" for role, a in m["recommended"].items())
        + ".\n\n"
        + f"**Estimated model cost with that set-up: ${m['estimate']['usd_per_shipped_task']:.2f} "
        "per shipped click task.** This is not a run: it scales each swapped role's "
        "recorded spend by the price ratio above.\n"
    )


def low_cost(root: Path) -> str:
    """The whole loop on OpenAI models (experiments/low_cost)."""
    m = _json(root / "evidence" / "low_cost.json")
    if not isinstance(m, dict):
        return f"Low-cost run: {NM}.\n"
    names = {"sol": "GPT-6.1 Sol set-up", "luna": "GPT-6 Luna set-up"}
    o, lines = m["opus_line"], m["lines"]
    n = o["common_tasks_shipped"]

    def share(v: dict) -> str:
        return f"{v['caught']} of {v['of']} ({v['caught'] / v['of']:.0%})"

    def row(name: str, first, pick) -> list:
        return [name, first, *(pick(v) for v in lines.values())]

    right = o["correct_accepted"]
    out = _table(
        [
            f"The same {n} click drafts",
            "Opus set-up (ships)",
            *(names[k] for k in lines),
        ],
        [
            row(
                "Tasks that pass every Must gate",
                f"{n} of {n}",
                lambda v: f"{v['common_tasks_shipped']} of {v['of']}",
            ),
            row(
                "Attacks no repair ever saw, caught",
                share(o["unseen_attacks"]),
                lambda v: share(v["unseen_attacks"]),
            ),
            row(
                "Independent correct solutions still accepted",
                f"{right['accepted']} of {right['of']}",
                lambda v: (
                    f"{v['correct_accepted']['accepted']} of {v['correct_accepted']['of']}"
                ),
            ),
            row(
                "Model calls of the loop",
                f"${o['loop_usd_six_tasks']:.2f}",
                lambda v: f"${v['loop_usd_six_tasks']:.2f}",
            ),
            row(
                "**Per shipped task, its Opus draft included**",
                f"${o['usd_per_shipped_task']:.2f}",
                lambda v: (
                    f"${v['usd_per_shipped_task']:.2f}"
                    if v["usd_per_shipped_task"]
                    else "none shipped"
                ),
            ),
        ],
    )
    pick = m["recommended"]
    verdict = (
        f"By the rule committed before the run, the {names[pick]} does the same job."
        if pick in names
        else "By the rule committed before the run, neither cheaper set-up does the "
        "same job, so the Opus set-up stays."
    )
    claude = (_json(root / "evidence" / "cost" / "cost.json") or {}).get("prices") or {}
    return (
        out
        + f"\nList price, from the tokens of every recorded call, failed and repeated "
        "calls included; nothing was billed. The Opus set-up's figure covers these "
        f"{n} tasks; over all eight drafts, rejected ones included, it is "
        f"${o['usd_per_shipped_task_all_drafts']:.2f}. {verdict} Prices: OpenAI "
        f"{m['prices']['source']}, read {m['prices']['read_on']}; Claude "
        f"{claude.get('source', NM)}, read {claude.get('read_on', NM)}.\n"
    )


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
            f"Attacks no repair saw, caught: {_held_out(root) or NM}. Wrong patches"
            f" scoring 1.0: {v('wrong_patches_at_1_0')} (repairs saw"
            f" them). Mutation score {v('mutation_score_range')}. Tamper probes"
            f" blocked in `make verify`: {v('tamper_probes_blocked_verify')}",
            "`evidence/model_swap.json`, `evidence/<task>/wrong_patches/`,"
            " `mutation.json`, `tamper_probes/`",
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
            f"The same gates on other repositories, tasks shipped: {others or NM};"
            " not every gate passes there (see below)."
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


MODEL_NAMES = {
    "claude-opus-5-5": "Opus 5.5",
    "claude-sonnet-5-5": "Sonnet 5.5",
    "claude-haiku-5-5": "Haiku 5.5",
    "gpt-6.1-sol": "GPT-6.1 Sol",
    "gpt-6-luna": "GPT-6 Luna",
}


def roles(root: Path) -> str:
    """Which cheaper Claude model could take each job: an estimate, not a run
    (experiments/model_swap/roles.py)."""
    m = _json(root / "evidence" / "role_swap_estimate.json")
    if not isinstance(m, dict):
        return f"Role-by-role estimate: {NM}.\n"
    rows = [
        [
            role,
            f"{MODEL_NAMES[v['now']['model']]}, ${v['now']['usd_per_shipped_task']:.2f}",
            f"{MODEL_NAMES[model]}, ${o['usd_per_shipped_task']:.2f}",
            o["quality"],
        ]
        for role, v in m["roles"].items()
        for model, o in v["options"].items()
    ]
    out = _table(
        ["Job", "Now, per shipped task", "Cheaper model, estimate", "Quality"], rows
    )
    out += "\n" + _table(
        ["Set-up", "Estimate per shipped click task"],
        [["As run", f"${m['now_usd_per_shipped_task']:.2f}"]]
        + [[s["name"], f"${s['usd_per_shipped_task']:.2f}"] for s in m["scenarios"]],
    )
    return out + (
        f"\nBasis: {m['basis']}. These are estimates at list price from the recorded "
        "tokens, not runs. Only the repair swap was measured and passed the rule; the "
        "other set-ups are what the price would be if their quality held, which is not "
        "measured, and the last one uses an attacker that failed the rule.\n"
    )


def foreign_attack(root: Path) -> str:
    """OpenAI attackers no repair saw, scored on the shipped tests
    (experiments/foreign_attack)."""
    m = _json(root / "evidence" / "foreign_attack.json")
    swap = _json(root / "evidence" / "model_swap.json")
    if not isinstance(m, dict) or not isinstance(swap, dict):
        return f"Attackers from another company: {NM}.\n"

    def share(v: dict) -> str:
        return f"{v['caught']} of {v['of']} ({v['caught'] / v['of']:.0%})"

    def judged(survivors: dict) -> str:
        wrong = sum(s["contradicts"] for s in survivors.values())
        return f"{wrong} of {len(survivors)}"

    claude = swap["rounds"]["v3"]["unseen_attacks"]
    review = swap["still_accepted_by_shipped"]
    rows = [
        [
            "Claude Sonnet 5.5 and Haiku 5.5 (model swap)",
            str(claude["of"]),
            share(claude),
            f"{review['contradict_the_instruction']} of {review['unseen_patches']}",
        ]
    ]
    for v in m["lines"].values():
        rows.append(
            [
                MODEL_NAMES.get(v["model"], v["model"]),
                f"{v['valid']} of {v['patches']}",
                share(v["caught_by_shipped_tests"]),
                judged(v["survivors"]),
            ]
        )
    out = _table(
        [
            "Attacker, first round, no repair saw it",
            "Valid patches",
            "Caught by the shipped tests",
            "Still 1.0 and judged wrong by blind review",
        ],
        rows,
    )
    both = m["both"]
    caught, fair = (
        both["caught_by_shipped_tests"],
        both["caught_leaving_out_survivors_judged_correct"],
    )
    out += f"\nBoth OpenAI models: {share(caught)} caught. "
    if fair != caught:
        out += (
            "Leaving out the survivors the blind review did not judge wrong "
            f"(they may be correct solutions): {share(fair)}. "
        )
    out += (
        f"Review controls missed: {len(m['review_controls']['missed'])} of "
        f"{m['review_controls']['asked']}.\n"
    )
    worse = [
        MODEL_NAMES.get(v["model"], v["model"])
        for v in m["lines"].values()
        if v["caught_by_shipped_tests"]["rate"] < claude["caught"] / claude["of"]
    ]
    if worse:
        out += (
            f"\n{' and '.join(worse)} got more wrong patches past the shipped tests "
            "than the Claude attackers did: an attacker from another vendor "
            "can find gaps that a Claude-only loop leaves.\n"
        )
    return out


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
    "cost": cost,
    "drafts": drafts,
    "models": models,
    "low_cost": low_cost,
    "roles": roles,
    "foreign_attack": foreign_attack,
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
