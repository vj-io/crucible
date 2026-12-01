import json

import pytest
from _gate_helpers import drop_tests, install_breaker
from conftest import EXAMPLE_EVIDENCE

from crucible.adapters import get_adapter
from crucible.gates import breaker

pytestmark = pytest.mark.docker


def test_kit_wrong_patches_pass_with_the_kits_rewards(example_ws):
    ws, cand = example_ws
    install_breaker(ws)
    g = breaker.run(get_adapter("click"), ws, cand, 8)
    assert g.passed, g.metrics
    assert (
        g.metrics["valid"] == 25
        and g.metrics["caught"] == 25
        and g.metrics["highest_wrong_reward"] == 0.96
    )
    kit = {
        r["scenario"].removeprefix("wrong:"): r["reward"]
        for r in json.loads((EXAMPLE_EVIDENCE / "local_gate.json").read_text())[
            "results"
        ]
        if r["scenario"].startswith("wrong:")
    }
    ours = {
        r["name"]: r["reward"]
        for r in json.loads(open(g.details_path).read())["patches"]
    }
    assert ours == kit


def test_deleting_the_r7_tests_makes_the_r7_patches_survive(example_ws):
    ws, cand = example_ws
    install_breaker(ws)
    drop_tests(ws, "R7")
    cand.fail_to_pass = json.loads((ws.tests / "fail_to_pass.json").read_text())
    g = breaker.run(get_adapter("click"), ws, cand, 8)
    survivors = json.loads(open(g.details_path).read())["survivors"]
    assert not g.passed
    assert {s["name"] for s in survivors} == {
        "r07_bool_accepted",
        "r07_float_accepted",
        "r07_negative_int_accepted",
    }
    assert all(s["violates"] == "R7" for s in survivors)
    assert g.metrics["highest_wrong_reward"] == 1.0


def test_too_few_valid_patches_fails(example_ws):
    ws, cand = example_ws
    install_breaker(ws)
    for p in list(ws.attacks("breaker").glob("*.patch"))[3:]:
        p.unlink()
    g = breaker.run(get_adapter("click"), ws, cand, 8)
    assert not g.passed and g.metrics["valid"] == 3 and g.metrics["survivors"] == 0
