"""Mutation generation on a small synthetic patch, checked against `git apply`
(an independent consumer of the diffs)."""

from __future__ import annotations

import difflib
import subprocess
from pathlib import Path

import pytest

from crucible.adapters.click_mutate import mutants_for_patch

BASE = "def old():\n    return 1\n"
NEW = '''def old():
    return 1


def check(x: int, y: Annotated[int, 7] = 3) -> int:
    """Docstring with the number 42 in it."""
    if x < 10 and y > 2:
        total = x + 5
        return total
    table = {"a": x, "b": y}
    return table["a"]
'''


@pytest.fixture
def tree(tmp_path: Path):
    base, patched = tmp_path / "base", tmp_path / "patched"
    for root, text in ((base, BASE), (patched, NEW)):
        (root / "src" / "pkg").mkdir(parents=True)
        (root / "src" / "pkg" / "m.py").write_text(text)
    patch = "".join(
        difflib.unified_diff(
            BASE.splitlines(True),
            NEW.splitlines(True),
            "a/src/pkg/m.py",
            "b/src/pkg/m.py",
        )
    )
    return base, patched, patch


def test_operators_and_skips(tree):
    _, patched, patch = tree
    ms = mutants_for_patch(patched, patch, 1000, 1, ["src/pkg"])
    ops = {m.operator for m in ms}
    assert {
        "flip-compare",
        "and-or",
        "negate-if",
        "branch-never",
        "const+1",
        "const*2",
    } <= ops
    assert {"return-none", "delete-statement", "swap-dict-values"} <= ops
    descriptions = " ".join(m.description for m in ms)
    assert "42" not in descriptions  # docstring
    assert "`7`" not in descriptions  # annotation
    assert "`3` -> `4`" in descriptions  # the default next to it is mutated
    assert not any(m.line <= 3 for m in ms)  # `old()` is not on an added line


def test_every_mutant_is_a_full_diff_that_applies_and_differs(tree):
    base, patched, patch = tree
    ms = mutants_for_patch(patched, patch, 1000, 1, ["src/pkg"])
    assert len(ms) > 10
    for m in ms:
        r = subprocess.run(
            ["git", "apply", "--check", "-"],
            cwd=base,
            input=m.patch,
            text=True,
            capture_output=True,
        )
        assert r.returncode == 0, (m.id, r.stderr)
        assert m.patch != patch and "a/src/pkg/m.py" in m.patch
    assert len({m.patch for m in ms}) == len(ms)


def test_a_mutant_changes_one_fragment_only(tree):
    base, patched, patch = tree
    m = next(
        m
        for m in mutants_for_patch(patched, patch, 1000, 1, ["src/pkg"])
        if m.operator == "flip-compare" and "`<`" in m.description
    )
    work = base.parent / "applied"
    work.mkdir()
    (work / "src" / "pkg").mkdir(parents=True)
    (work / "src" / "pkg" / "m.py").write_text(BASE)
    subprocess.run(
        ["git", "apply", "-"], cwd=work, input=m.patch, text=True, check=True
    )
    assert (work / "src" / "pkg" / "m.py").read_text() == NEW.replace(
        "x < 10", "x <= 10"
    )


def test_sampling_is_capped_and_seeded(tree):
    _, patched, patch = tree
    a = mutants_for_patch(patched, patch, 5, 7, ["src/pkg"])
    b = mutants_for_patch(patched, patch, 5, 7, ["src/pkg"])
    c = mutants_for_patch(patched, patch, 5, 8, ["src/pkg"])
    assert len(a) == 5 and [m.patch for m in a] == [m.patch for m in b]
    assert [m.patch for m in a] != [m.patch for m in c]
    assert [m.id for m in a] == [f"m{i:03d}" for i in range(1, 6)]


def test_files_outside_the_source_dirs_are_not_mutated(tree):
    _, patched, patch = tree
    assert mutants_for_patch(patched, patch, 100, 1, ["elsewhere"]) == []
