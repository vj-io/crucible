"""tools/sync_docs.py on the current tree, on a fixture tree, and the docs' links."""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest

from crucible.config import ROOT

_spec = importlib.util.spec_from_file_location(
    "sync_docs", ROOT / "tools" / "sync_docs.py"
)
sync = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sync)

# Written by the pipeline, so absent until a run has produced them.
GENERATED = ("report/", "tasks/", "dist/")


def _w(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data if isinstance(data, str) else json.dumps(data))


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """A repo root with the real docs, the real config and no run data."""
    for f in sync.DOCS:
        shutil.copy(ROOT / f, tmp_path / f)
    _w(
        tmp_path / "config" / "crucible.yaml",
        (ROOT / "config" / "crucible.yaml").read_text(),
    )
    return tmp_path


def _full(root: Path) -> None:
    item = lambda d: {"value": 1, "display": d, "source": []}  # noqa: E731
    _w(
        root / "evidence" / "summary.json",
        {
            "headline": {
                "tasks_shipped": item("5 of 8 planned"),
                "model_calls": item("77"),
            }
        },
    )
    _w(
        root / "evidence" / "set" / "funnel.json",
        {"planned": 8, "rejected_per_gate": {"G13 novelty": [{"id": "a"}]}},
    )
    _w(
        root / "evidence" / "ledger_index.json",
        {
            "per_agent": {
                "setter": {
                    "calls": 3,
                    "input_tokens": 10,
                    "output_tokens": 20,
                    "seconds": 9.4,
                }
            },
            "per_model": {
                "opus": {
                    "calls": 3,
                    "input_tokens": None,
                    "output_tokens": None,
                    "seconds": None,
                }
            },
        },
    )
    t = root / "tasks" / "click-x"
    _w(
        t / "certificate.json",
        {
            "slot": {
                "subsystem": "param-types",
                "change_kind": "extension",
                "depth": "paired",
            },
            "wrong_patches": [{"reward": 0.5}, {"reward": 0.9}],
            "second_solutions": [
                {"name": "sonnet-1", "model": "sonnet", "reward": 0.5},
                {"name": "sonnet-2", "model": "sonnet", "reward": 1.0},
            ],
            "provenance": {"human_edits": []},
        },
    )
    _w(t / "instruction.md", "# Fallback title\n")
    _w(
        root / "evidence" / "click-x" / "candidate.json",
        {"title": "X type", "requirements": [{}, {}, {}], "fail_to_pass": ["a", "b"]},
    )


def test_current_tree_says_not_measured(tree: Path):
    assert sync.main(["--root", str(tree)]) == 0
    text = (tree / "README.md").read_text()
    assert "not measured yet" in text
    assert sync.main(["--root", str(tree), "--check"]) == 0


def test_fixture_summary_fills_blocks(tree: Path):
    _full(tree)
    assert sync.main(["--root", str(tree)]) == 0
    readme = (tree / "README.md").read_text()
    assert "| Tasks shipped | 5 of 8 planned |" in readme
    assert "| Model calls | 77 |" in readme
    assert "Attacks no repair saw" not in readme  # no model_swap.json: no row
    assert "G13 novelty (1)" in readme
    assert (
        "| `click-x` | X type | param-types | extension | paired | 3 | 2 | 0.90"
        " | 1.00 (sonnet) |" in readme
    )
    tech = (tree / "TECHNICAL.md").read_text()
    assert "| setter | 3 | 10 | 20 | 9 |" in tech
    assert "| Pinned commit | `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |" in tech
    # a value the fixture lacks is not invented: it leaves the headline table
    # and is named in the limits text instead
    assert "| Model cost per shipped task at list price" not in readme
    (line,) = [ln for ln in readme.splitlines() if ln.startswith("Not measured")]
    assert "Model cost per shipped task" in line and "Tasks shipped" not in line


def test_model_comparison_blocks(tree: Path):
    of = lambda k, n: {"caught": k, "of": n, "rate": k / n}  # noqa: E731
    assert "not measured" in sync.models(tree) + sync.drafts(tree) + sync.cost(tree)
    arm = {
        "known_holes": of(8, 10),
        "unseen": of(30, 40),
        "pregate_passed": 1,
        "usd": 2.0,
        "effort": ["medium"],
    }
    arm["correct_accepted"] = {"accepted": 5, "of": 6}
    _w(
        tree / "evidence" / "model_swap.json",
        {
            "tasks": ["a", "b"],
            "breaker": {
                "opus": {"patches": 9, "confirmed": 7, "usd": 1.5, "effort": ["xhigh"]}
            },
            "repair": {"opus": arm, "haiku": arm},
            "recommended": {"repair": "haiku", "breaker": "opus"},
            "estimate": {"usd_per_shipped_task": 12.5},
            "still_accepted_by_shipped": {
                "unseen_patches": 3,
                "contradict_the_instruction": 2,
            },
            "rounds": {
                v: {
                    "shown_attacks": of(i, 4),
                    "unseen_attacks": of(1, 4),
                    "unseen_that_fooled_the_first_draft": of(i, 5),
                }
                for i, v in enumerate(("v0", "v1", "v2", "v3"))
            },
        },
    )
    assert "| Shipped | 1 of 4 (25%) | 3 of 4 (75%) |" in sync.drafts(tree)
    assert "| First draft | aimed at this draft | 0 of 4 (0%) |" in sync.drafts(tree)
    assert (
        "5 of the unseen patches fooled the first draft. 3 still fool"
        in sync.drafts(tree)
    )
    text = sync.models(tree)
    assert "| Confirmed holes found | 7 |\n| Effort setting | xhigh |" in text
    assert (
        "| Tasks whose repaired tests pass the basic checks | 1 of 2 | 1 of 2 |" in text
    )
    assert "| Unseen attacks caught | 30 of 40 (75%) | 30 of 40 (75%) |" in text
    assert "Haiku 5.5 for repair and Opus 5.5 for breaker" in text
    assert "$12.50 per shipped click task" in text
    head = sync.headline(tree)
    assert head.splitlines()[2] == (
        "| Attacks no repair saw, caught by the shipped tests | 1 of 4 (25%) |"
    )
    assert sync._held_out(tree) == "1 of 4 (25%)"


def test_low_cost_block(tree: Path):
    assert "not measured" in sync.low_cost(tree)
    of = lambda k, n: {"caught": k, "of": n}  # noqa: E731
    line = {
        "common_tasks_shipped": 5,
        "of": 6,
        "unseen_attacks": of(30, 40),
        "correct_accepted": {"accepted": 9, "of": 10},
        "loop_usd_six_tasks": 3.0,
        "usd_per_shipped_task": 1.25,
    }
    data = {
        "prices": {"source": "https://openai.example", "read_on": "2026-12-17"},
        "opus_line": {
            "common_tasks_shipped": 6,
            "unseen_attacks": of(36, 40),
            "correct_accepted": {"accepted": 10, "of": 10},
            "loop_usd_six_tasks": 60.0,
            "usd_per_shipped_task": 12.0,
            "usd_per_shipped_task_all_drafts": 15.0,
        },
        "lines": {"sol": line, "luna": {**line, "usd_per_shipped_task": None}},
        "recommended": "opus",
    }
    _w(tree / "evidence" / "low_cost.json", data)
    text = sync.low_cost(tree)
    assert "| Tasks that pass every Must gate | 6 of 6 | 5 of 6 | 5 of 6 |" in text
    assert "| 36 of 40 (90%) | 30 of 40 (75%) |" in text
    assert "| $12.00 | $1.25 | none shipped |" in text
    assert "neither cheaper set-up does the same job" in text and "$15.00" in text
    _w(tree / "evidence" / "low_cost.json", {**data, "recommended": "sol"})
    assert "the GPT-6.1 Sol set-up does the same job" in sync.low_cost(tree)


def test_portability_rows_come_from_each_output_root(tree: Path):
    item = lambda d: {"value": 1, "display": d, "source": []}  # noqa: E731
    zod = tree / "portability" / "zod" / "evidence"
    _w(
        zod / "summary.json",
        {
            "headline": {
                "tasks_shipped": item("3 of 8 planned"),
                "harbor_as_expected": item("3 of 3"),
                "candidates_rejected": item("not measured"),
            }
        },
    )
    # The output root's baseline wins over the root-level baseline-only run.
    _w(zod / "baseline-zod" / "summary.json", {"stable_pass_count": 2645})
    _w(tree / "evidence" / "baseline-zod" / "summary.json", {"stable_pass_count": 9})
    _w(
        tree / "evidence" / "baseline-jsoncpp" / "summary.json",
        {"stable_pass_count": 7},
    )
    (tree / "portability" / "zod" / "report").mkdir(parents=True)
    (tree / "portability" / "zod" / "report" / "index.html").write_text("<html>")
    assert sync.main(["--root", str(tree)]) == 0
    readme = (tree / "README.md").read_text()
    # one column per output root, the root with most shipped tasks first
    assert "| Measure | zod | jsoncpp |" in readme
    assert "| Tasks shipped | 3 of 8 planned | not measured yet |" in readme
    assert "| Candidates rejected | not measured yet | not measured yet |" in readme
    assert "| Language | typescript | cpp |" in readme
    # a dashboard link only where the dashboard exists
    dash = "| Dashboard | [zod dashboard](portability/zod/report/index.html) | not measured yet |"
    assert dash in readme
    block = readme.split("| Measure | zod | jsoncpp |")[1].split("<!--")[0]
    assert "click" not in block
    tech = (tree / "TECHNICAL.md").read_text()
    assert "| 2645 |" in tech and "| 9 |" not in tech
    assert "| 7 |" in tech  # no output-root baseline yet: the root one is used


def test_check_detects_stale_block_then_sync_fixes_it(tree: Path):
    sync.main(["--root", str(tree)])
    _full(tree)  # new evidence arrives
    assert sync.main(["--root", str(tree), "--check"]) == 1  # stale: must fail
    assert sync.main(["--root", str(tree)]) == 0
    assert sync.main(["--root", str(tree), "--check"]) == 0  # current: must pass


def test_hand_edit_inside_block_is_stale(tree: Path):
    _full(tree)
    sync.main(["--root", str(tree)])
    f = tree / "README.md"
    text = f.read_text()
    assert "| Tasks shipped | 5 of 8 planned |" in text
    f.write_text(
        text.replace("| Tasks shipped | 5 of 8 planned |", "| Tasks shipped | 99 |")
    )
    assert sync.main(["--root", str(tree), "--check"]) == 1


def test_new_headline_rows_and_unmeasured_rows_leave_the_table(tree: Path):
    item = lambda d: {"value": 1, "display": d, "source": []}  # noqa: E731
    _w(
        tree / "evidence" / "summary.json",
        {
            "headline": {
                "wrong_patches_at_1_0": item("0 of 350"),
                "tamper_probes_blocked": item("36 of 36"),
                "tamper_probes_blocked_verify": item("54 of 54 (9 per task)"),
                "replay_identical": item("6 of 6 packages"),
                "model_call_hours_per_shipped_task": item("1.9 h"),
                "agent_solve_rate": item("not measured"),
            }
        },
    )
    sync.main(["--root", str(tree)])
    readme = (tree / "README.md").read_text()
    for row in (
        "| Wrong patches scoring 1.0 (same set, not held out) | 0 of 350 |",
        "| Tamper probes blocked, forge gate G9 | 36 of 36 |",
        "| Tamper probes blocked, `make verify` | 54 of 54 (9 per task) |",
        "| Packages rebuilt byte-identical from the ledger, `make replay` | 6 of 6 packages |",
        "| Model-call time per shipped task, summed over parallel calls | 1.9 h |",
    ):
        assert row in readme, row
    assert "| Agent solve rate" not in readme
    assert "Not measured in this run: Tasks shipped;" in readme
    assert "Agent solve rate (calibration)" in readme


def test_declared_failures_of_the_output_roots(tree: Path):
    t = tree / "portability" / "jsoncpp" / "tasks"
    _w(
        t / "jsoncpp-a" / "certificate.json",
        {
            "gates": [
                {
                    "gate": "G8 breaker",
                    "priority": "should",
                    "passed": False,
                    "metrics": {"patches": 4, "survivors": 1},
                },
                {"gate": "G7 mutation", "priority": "must", "passed": True},
            ],
            "wrong_patches": [
                {"name": "r3_survivor", "reward": 1.0},
                {"name": "r1_caught", "reward": 0.5},
            ],
        },
    )
    _w(
        t / "jsoncpp-b" / "certificate.json",
        {"gates": [{"gate": "G8 breaker", "priority": "should", "passed": True}]},
    )
    sync.main(["--root", str(tree)])
    readme = (tree / "README.md").read_text()
    row = "| `jsoncpp-a` | G8 breaker | patches 4, survivors 1; scoring 1.0: `r3_survivor` |"
    assert row in readme
    assert "jsoncpp-b" not in readme and "r1_caught" not in readme
    # the click block still reads only tasks/
    assert "No shipped task failed a Should gate." in readme


def test_criteria_rows_use_the_rubric_and_link_their_sections(tree: Path):
    _full(tree)
    (tree / "docs").mkdir()
    shutil.copy(ROOT / "docs" / "OFFICIAL_REQUIREMENTS.md", tree / "docs")
    sync.main(["--root", str(tree)])
    readme = (tree / "README.md").read_text()
    block = readme.split("<!-- crucible:numbers:start criteria -->")[1].split(
        "<!-- crucible:numbers:end -->"
    )[0]
    rubric = sync._rubric(ROOT)
    assert len(rubric) == 5  # the check examined the real rubric table
    rows = [ln for ln in block.splitlines() if ln.startswith("| [")]
    assert len(rows) == len(rubric)
    heads = {
        re.sub(r"[^\w\- ]", "", h.lower()).strip().replace(" ", "-")
        for h in re.findall(r"^#+\s+(.+)$", readme, re.M)
    }
    for (name, weight), row in zip(rubric, rows, strict=True):
        anchor = re.search(r"\]\(#([^)]+)\)", row).group(1)
        assert row.startswith(f"| [{name}](#") and f"| {weight} |" in row
        assert anchor in heads, anchor  # README has "### <name> (<weight>)"
    assert "Tasks shipped: 5 of 8 planned, manual edits: 0." in block


def test_unknown_block_and_unbalanced_markers_fail(tree: Path):
    f = tree / "README.md"
    f.write_text(
        f.read_text()
        + "\n<!-- crucible:numbers:start nope -->\n<!-- crucible:numbers:end -->\n"
    )
    assert sync.main(["--root", str(tree), "--check"]) == 1
    f.write_text("<!-- crucible:numbers:start tasks -->\n")
    assert sync.main(["--root", str(tree), "--check"]) == 1


def test_real_docs_are_in_sync_shape():
    """Every block in the real docs is known and closed."""
    for doc in sync.DOCS:
        _, problems = sync.sync_text((ROOT / doc).read_text(), ROOT)
        assert problems == []


@pytest.mark.parametrize("doc", sync.DOCS)
def test_relative_links_resolve(doc: str):
    text = (ROOT / doc).read_text()
    links = re.findall(r"\]\(([^)\s]+)\)", text)
    assert links  # the check examined something
    for link in links:
        if re.match(r"[a-z]+:", link):
            continue
        target, _, anchor = link.partition("#")
        if target.startswith(GENERATED):
            continue
        assert (ROOT / target if target else ROOT / doc).exists(), f"{doc}: {link}"
        if anchor and target.endswith(".md") or (anchor and not target):
            md = (ROOT / (target or doc)).read_text()
            heads = {
                re.sub(r"[^\w\- ]", "", h.lower()).strip().replace(" ", "-")
                for h in re.findall(r"^#+\s+(.+)$", md, re.M)
            }
            assert anchor in heads, f"{doc}: anchor {link}"


@pytest.mark.parametrize("rerun, word", [(False, "no"), (True, "yes")])
def test_verify_block_says_whether_harbor_was_rerun(tree: Path, rerun, word):
    cell = {"passed": True, "cell": "9/9"}
    _w(
        tree / "evidence" / "verify.json",
        {
            "passed": True,
            "harbor_matrix_rerun": rerun,
            "tasks": {"click-x": {"checks": {"tamper": cell}}},
        },
    )
    sync.main(["--root", str(tree)])
    readme = (tree / "README.md").read_text()
    assert "| `click-x` | 9/9 |" in readme
    assert f"(`ARGS=--harbor`): {word}." in readme
