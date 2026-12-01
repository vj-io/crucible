import json

import pytest
from _gate_helpers import drop_tests

from crucible.adapters import get_adapter
from crucible.config import load_config
from crucible.gates import mutation

pytestmark = pytest.mark.docker


def _run(ws, cand, **kw):
    return mutation.run(get_adapter("click"), ws, cand, load_config(), **kw)


def test_example_is_fully_killed(example_ws):
    ws, cand = example_ws
    g = _run(ws, cand)
    assert (
        g.passed
        and g.metrics["total"] == 60
        and g.metrics["killed"] == 60
        and g.metrics["score"] == 1.0
    )
    assert len(list(ws.attacks("mutants").glob("*.patch"))) == 60
    manifest = json.loads((ws.attacks("mutants") / "manifest.json").read_text())
    assert manifest["m001"]["origin"] == "mutation"


def test_deleting_the_r7_tests_leaves_survivors_on_the_r7_lines(example_ws):
    ws, cand = example_ws
    drop_tests(ws, "R7")
    g = _run(ws, cand)
    survivors = json.loads(open(g.details_path).read())["survivors"]
    assert g.metrics["survivors"] == len(survivors) >= 1
    # the line that rejects negative ints, which only the R7 tests exercise
    assert all(
        "value >= 0" in s["description"] or "value" in s["description"]
        for s in survivors
    )
    assert any("value >= 0 else None" in s["description"] for s in survivors)
    assert g.metrics["killed"] < g.metrics["total"]


def test_threshold_fails_when_too_many_survive(example_ws):
    ws, cand = example_ws
    drop_tests(ws, "R7")
    cfg = load_config().model_copy(deep=True)
    cfg.gates.mutation.min_score = 0.99
    g = mutation.run(get_adapter("click"), ws, cand, cfg)
    assert not g.passed and g.metrics["score"] < 0.99


def test_judge_marked_equivalent_mutants_leave_the_denominator(example_ws):
    ws, cand = example_ws
    drop_tests(ws, "R7")
    first = _run(ws, cand)
    survivors = {
        s["name"] for s in json.loads(open(first.details_path).read())["survivors"]
    }
    second = _run(ws, cand, equivalent=survivors)
    assert second.metrics["survivors"] == 0 and second.metrics["equivalent"] == len(
        survivors
    )
    assert second.metrics["score"] == 1.0
