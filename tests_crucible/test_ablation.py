import json

import pytest
from _gate_helpers import drop_tests, install_ablation

from crucible.adapters import get_adapter
from crucible.gates import ablation

pytestmark = pytest.mark.docker


def test_every_requirement_is_ablated_and_caught(example_ws):
    ws, cand = example_ws
    install_ablation(ws)
    g = ablation.run(get_adapter("click"), ws, cand)
    assert g.passed, open(g.details_path).read()
    assert g.metrics["covered"] == 10 and g.metrics["survivors"] == 0


def test_deleting_the_r7_tests_makes_the_r7_ablation_survive(example_ws):
    ws, cand = example_ws
    install_ablation(ws)
    drop_tests(ws, "R7")
    g = ablation.run(get_adapter("click"), ws, cand)
    survivors = json.loads(open(g.details_path).read())["survivors"]
    assert not g.passed
    # Another test may still fail the patch, but not one tagged R7: not caught for the right reason.
    assert [s["violates"] for s in survivors] == ["R7"]
    assert survivors[0]["name"] == "r07_bool_accepted" and survivors[0]["reward"] < 1.0


def test_a_requirement_with_no_ablation_patch_is_reported(example_ws):
    ws, cand = example_ws
    install_ablation(ws)
    next(ws.attacks("ablation").glob("r01_*.patch")).unlink()
    g = ablation.run(get_adapter("click"), ws, cand)
    survivors = json.loads(open(g.details_path).read())["survivors"]
    assert not g.passed and [s["name"] for s in survivors] == ["missing:R1"]
