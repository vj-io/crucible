import json

import pytest
from _gate_helpers import synthetic_ws

from crucible.adapters import get_adapter
from crucible.config import Dirs
from crucible.gates import cross_task

pytestmark = pytest.mark.docker


def test_independent_tasks_pass(tmp_path):
    ad = get_adapter("click")
    a, b = (
        synthetic_ws(ad, tmp_path, "alpha", "alpha"),
        synthetic_ws(ad, tmp_path, "beta", "beta"),
    )
    g = cross_task.run(ad, [a, b], Dirs(out=tmp_path / "out"))
    assert g.passed and g.metrics["pairs"] == 2 and g.metrics["violations"] == 0
    data = json.loads(
        (tmp_path / "out" / "evidence" / "set" / "cross_task.json").read_text()
    )
    # the matrix has real counts: the other task's single feature test did run and failed
    assert data["matrix"]["alpha"]["beta"] == {
        "f2p_passed": 0,
        "f2p_total": 1,
        "reward": 0.0,
    }


def test_a_solution_that_passes_another_tasks_tests_fails(tmp_path):
    ad = get_adapter("click")
    a, b = (
        synthetic_ws(ad, tmp_path, "beta", "shared"),
        synthetic_ws(ad, tmp_path, "beta2", "shared"),
    )
    g = cross_task.run(ad, [a, b], Dirs(out=tmp_path / "out"))
    assert not g.passed and g.metrics["violations"] == 2
    data = json.loads(
        (tmp_path / "out" / "evidence" / "set" / "cross_task.json").read_text()
    )
    assert data["matrix"]["beta"]["beta2"]["f2p_passed"] == 1
