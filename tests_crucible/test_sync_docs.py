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
    assert "G13 novelty (1)" in readme
    assert (
        "| `click-x` | X type | param-types | extension | paired | 3 | 2 | 0.90 |"
        in readme
    )
    tech = (tree / "TECHNICAL.md").read_text()
    assert "| setter | 3 | 10 | 20 | 9 |" in tech
    assert "| Pinned commit | `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |" in tech
    # a value the fixture lacks stays unmeasured, not invented
    assert (
        "| Cost" not in readme
        and "| Model cost per shipped task | not measured yet |" in readme
    )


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
    assert sync.main(["--root", str(tree)]) == 0
    readme = (tree / "README.md").read_text()
    row = "| zod | typescript | 3 of 8 planned | not measured yet | 3 of 3 | `portability/zod/` |"
    assert row in readme
    assert (
        "| jsoncpp | cpp | not measured yet | not measured yet | not measured yet |"
        in readme
    )
    assert "| click |" not in readme.split("Output root")[1].split("\n\n")[0]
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
    sync.main(["--root", str(tree)])
    f = tree / "README.md"
    f.write_text(
        f.read_text().replace(
            "| Tasks shipped | not measured yet |", "| Tasks shipped | 99 |"
        )
    )
    assert sync.main(["--root", str(tree), "--check"]) == 1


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
