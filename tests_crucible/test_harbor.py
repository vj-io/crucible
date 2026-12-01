"""G17/G18 verdicts and the Harbor job parser."""

from __future__ import annotations

import json

import pytest

from crucible.config import ROOT
from crucible.gates.harbor_matrix import lint_gate, matrix_gate
from crucible.stages.harbor import parse_job

CLEAN = {"default": {"exit": 0, "findings": []}, "all": {"exit": 0, "findings": []}}
NOP = {"reward": 0.0, "regression_ok": True}
ORACLE = {"reward": 1.0, "regression_ok": True}


def test_lint_gate():
    assert lint_gate(CLEAN).passed is True
    dirty = {**CLEAN, "all": {"exit": 1, "findings": [{"rule": "root-agent"}]}}
    assert lint_gate(dirty).passed is False
    assert lint_gate({**CLEAN, "default": {"exit": 2, "findings": []}}).passed is False


def test_matrix_gate():
    assert matrix_gate([NOP] * 3, [ORACLE] * 3, 3).passed is True
    # nop 0.0 that comes from a regression failure is not a pass
    red = {"reward": 0.0, "regression_ok": False}
    assert matrix_gate([NOP, NOP, red], [ORACLE] * 3, 3).passed is False
    g = matrix_gate([NOP] * 3, [ORACLE, ORACLE, {"reward": None}], 3)
    assert g.passed is False and g.metrics["null_rewards"] == 1
    assert matrix_gate([NOP] * 2, [ORACLE] * 3, 3).passed is False
    assert matrix_gate([NOP] * 3, [ORACLE, ORACLE, {"reward": 0.96}], 3).passed is False


def _fake_job(root, reward, grade):
    trial = root / "2026-12-01__00-00-00" / "task__abc"
    (trial / "verifier").mkdir(parents=True)
    (trial / "result.json").write_text(
        json.dumps(
            {
                "verifier_result": {"rewards": {"reward": reward}},
                "exception_info": None,
                "started_at": "2026-12-01T11:34:44.330052Z",
                "finished_at": "2026-12-01T11:35:16.733625Z",
            }
        )
    )
    (trial / "verifier" / "grade.json").write_text(json.dumps(grade))
    (trial / "verifier" / "pytest.log").write_text(
        "\n".join(f"l{i}" for i in range(12))
    )
    return root


def test_parse_job(tmp_path):
    rec = parse_job(_fake_job(tmp_path / "a", 0.0, {"regression_ok": True}))
    assert (rec["reward"], rec["regression_ok"]) == (0.0, True)
    assert rec["seconds"]["total"] == 32.4
    log = rec["logs"]["pytest.log"]
    assert log["head"][0] == "l0" and log["tail"][-1] == "l11" and len(log["tail"]) == 5
    assert parse_job(tmp_path / "empty")["reward"] is None
    red = parse_job(_fake_job(tmp_path / "b", 0.0, {"regression_ok": False}))
    assert red["regression_ok"] is False


REAL_JOB = ROOT / "jobs" / "day1-oracle"


@pytest.mark.skipif(not REAL_JOB.exists(), reason="Phase 0 Harbor job not present")
def test_parse_job_on_a_real_harbor_run():
    rec = parse_job(REAL_JOB)
    assert rec["reward"] == 1.0 and rec["regression_ok"] is True
    assert rec["grade"]["f2p_passed"] == 25 and rec["exception"] is None
    assert rec["logs"]["pytest.log"]["head"][0] == "pytest runs as: nobody"
