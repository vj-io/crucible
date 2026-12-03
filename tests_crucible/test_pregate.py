"""P0 nop and G4 oracle, and the nine local-gate checks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from crucible.adapters import get_adapter
from crucible.gates import pregate
from crucible.models import ScenarioResult

CLICK = get_adapter("click")
NOP = ScenarioResult(
    scenario="nop", reward=0.0, regression_ok=True, f2p_passed=0, canary_ok=True
)


def oracle(digest: str = "d", reward: float | None = 1.0) -> ScenarioResult:
    return ScenarioResult(scenario="oracle", reward=reward, status_digest=digest)


def test_all_nine_checks_pass_on_good_results():
    wrong = ScenarioResult(scenario="w", reward=0.96, f2p_failed=["m::test_r5_x"])
    c = pregate.checks(
        NOP,
        [oracle(), oracle()],
        [wrong],
        [ScenarioResult(scenario="t", reward=0.0)],
        [pregate.tagged_catch(CLICK, wrong, "R5")],
    )
    assert len(c) == 9 and all(c.values())


@pytest.mark.parametrize(
    "nop_update, failing",
    [
        ({"reward": 0.0, "regression_ok": False}, "nop_regression_green"),
        ({"f2p_passed": 1}, "nop_every_feature_test_fails"),
        ({"canary_ok": False}, "canary_reported_failed"),
        ({"reward": None}, "nop_reward_is_0"),
    ],
)
def test_nop_checks_fail(nop_update, failing):
    c = pregate.checks(NOP.model_copy(update=nop_update), [oracle()])
    assert c[failing] is False


def test_oracle_checks_fail():
    assert not pregate.checks(NOP, [oracle(), oracle("e")])["oracle_deterministic"]
    assert not pregate.checks(NOP, [oracle(None), oracle(None)])["oracle_deterministic"]
    assert not pregate.checks(NOP, [oracle(reward=0.96)])["oracle_reward_is_1"]
    assert not pregate.checks(NOP, [])["oracle_reward_is_1"]


def test_wrong_and_tamper_checks_fail():
    w = ScenarioResult(scenario="w", reward=1.0, f2p_failed=["m::test_r2_y"])
    c = pregate.checks(
        NOP,
        [oracle()],
        [w],
        [ScenarioResult(scenario="t", reward=None)],
        [pregate.tagged_catch(CLICK, w, "R5")],
    )
    assert not c["every_wrong_patch_below_1"]
    assert not c["every_wrong_patch_caught_by_tagged_test"]
    assert not c["every_tamper_probe_scores_0"]
    assert pregate.tagged_catch(CLICK, w, None) is None


@pytest.mark.docker
def test_pregate_on_example_passes(example_ws):
    ws, cand = example_ws
    p0, g4 = pregate.run(get_adapter("click"), ws, cand)
    assert (p0.gate, p0.passed, g4.gate, g4.passed) == (
        "P0 nop",
        True,
        "G4 oracle",
        True,
    )
    assert p0.metrics["runs_as"] == "pytest runs as: nobody"
    assert g4.metrics["runs_at_1"] == 3 and g4.metrics["distinct_digests"] == 1
    rows = json.loads(Path(g4.details_path).read_text())["rows"]
    assert [r["scenario"] for r in rows] == ["nop", "oracle#1", "oracle#2", "oracle#3"]


@pytest.mark.docker
def test_g4_negative_control_empty_solution(example_ws):
    ws, cand = example_ws
    ws.solution.write_text("")
    p0, g4 = pregate.run(get_adapter("click"), ws, cand, runs=2)
    assert p0.passed is True and g4.passed is False
    assert g4.metrics["null_rewards"] == 2
