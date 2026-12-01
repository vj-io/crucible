import json

import pytest

from crucible.gates import judge

GOOD = {
    "scores": {
        "clarity": {"score": 5, "reason": "x"},
        "scope": {"score": 4, "reason": "y"},
    },
    "novelty": {"verdict": "new", "reason": "z"},
    "bug_fix": {"verdict": "feature", "reason": "z"},
    "spec_gaps": [{"test": "t", "verdict": "solver-error"}],
    "mutants": [],
    "pass": True,
}


def _run(ws, cand, data):
    ws.judge_file.write_text(data if isinstance(data, str) else json.dumps(data))
    return judge.run(ws, cand, 4)


def test_good_verdict_passes(example_ws):
    ws, cand = example_ws
    g = _run(ws, cand, GOOD)
    assert g.passed and g.metrics["min_rubric_score"] == 4


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["scores"]["clarity"].update(score=3),
        lambda d: d.update(novelty={"verdict": "duplicate"}),
        lambda d: d.update(bug_fix={"verdict": "bug-fix"}),
        lambda d: d.update(
            spec_gaps=[{"test": "t", "verdict": "spec-gap", "missing": "m"}]
        ),
        lambda d: d.update(scores={}),
        lambda d: d.pop("bug_fix"),
    ],
)
def test_each_rule_fails(example_ws, change):
    ws, cand = example_ws
    data = json.loads(json.dumps(GOOD))
    change(data)
    assert not _run(ws, cand, data).passed


def test_plain_integer_scores_are_accepted(example_ws):
    ws, cand = example_ws
    assert _run(ws, cand, {**GOOD, "scores": {"clarity": 5, "scope": 4}}).passed


def test_missing_and_unparseable_files_fail_with_a_reason(example_ws):
    ws, cand = example_ws
    g = judge.run(ws, cand, 4)
    assert not g.passed and "missing" in g.metrics["reasons"]
    g = _run(ws, cand, "{not json")
    assert not g.passed and "not valid JSON" in g.metrics["reasons"]
    assert not _run(ws, cand, "[1, 2]").passed
