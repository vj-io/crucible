import shutil

import pytest
from _gate_helpers import WRONG

from crucible.adapters import get_adapter
from crucible.gates import second_solution

pytestmark = pytest.mark.docker


def test_the_reference_itself_is_not_a_second_solution(example_ws):
    ws, cand = example_ws
    d = ws.attacks("solver")
    d.mkdir(parents=True)
    # same patch with different whitespace and an extra `index` line
    (d / "ref.patch").write_text(
        "index 1234..5678 100644\n" + ws.solution.read_text().replace("    ", "   ")
    )
    g = second_solution.run(get_adapter("click"), ws, cand)
    assert not g.passed and g.metrics["independent"] == 0


def test_a_patch_scoring_below_one_fails(example_ws):
    ws, cand = example_ws
    d = ws.attacks("solver")
    d.mkdir(parents=True)
    shutil.copy(WRONG / "r10_custom_metavar.patch", d)
    g = second_solution.run(get_adapter("click"), ws, cand)
    assert not g.passed and g.metrics["best_reward"] == 0.96


def test_a_different_patch_scoring_one_passes(example_ws):
    ws, cand = example_ws
    d = ws.attacks("solver")
    d.mkdir(parents=True)
    # Same behaviour, written differently: rename the private unit table.
    (d / "alt.patch").write_text(
        ws.solution.read_text().replace("_units", "_unit_table")
    )
    g = second_solution.run(get_adapter("click"), ws, cand)
    assert g.passed and g.metrics["independent"] == 1
