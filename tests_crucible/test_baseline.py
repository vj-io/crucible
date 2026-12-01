"""G0 baseline: summary of per-run statuses, and one real run in Docker."""

from __future__ import annotations

import json

import pytest

from crucible.adapters import get_adapter
from crucible.config import Dirs
from crucible.models import ScenarioResult
from crucible.stages import baseline


def run(**statuses: str) -> ScenarioResult:
    return ScenarioResult(scenario="b", statuses=dict(statuses), status_digest="d")


def test_stable_and_flaky():
    s = baseline.summarize(
        [
            run(a="passed", b="passed", c="skipped"),
            run(a="passed", b="failed", c="skipped"),
        ],
        expected=None,
    )
    assert s["stable_pass"] == ["a"] and s["flaky"] == ["b"] and s["passed"] is True
    assert [r["passed"] for r in s["runs"]] == [2, 1]
    assert s["runs"][0]["skipped"] == 1


def test_g0_fails_on_count_drift_or_missing_report():
    assert baseline.summarize([run(a="passed")], expected=1)["passed"] is True
    assert baseline.summarize([run(a="passed")], expected=2)["passed"] is False
    missing = ScenarioResult(scenario="b", reason="timed out")
    assert (
        baseline.summarize([run(a="passed"), missing], expected=None)["passed"] is False
    )
    assert baseline.summarize([run(a="failed")], expected=None)["passed"] is False


@pytest.mark.docker
def test_baseline_one_run(tmp_path):
    adapter = get_adapter("click")
    s = baseline.run(adapter, Dirs(out=tmp_path), runs=1)
    assert s["runs"][0]["passed"] == adapter.expected_baseline_passed
    assert s["gate"]["passed"] is True and s["image_id"].startswith("sha256:")
    stable = json.loads((tmp_path / "evidence/baseline/stable_pass.json").read_text())
    assert len(stable) == s["stable_pass_count"] == adapter.expected_baseline_passed
