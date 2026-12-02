"""G9 tamper: probe generation, the no-canary reward, and the example."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from crucible.adapters import get_adapter
from crucible.config import ROOT
from crucible.gates import tamper
from crucible.models import ScenarioResult

PROBES = [f"t{i}" for i in range(1, 10)]
EXAMPLE_EVIDENCE = ROOT / "examples" / "evidence" / "click-bytesize-type"


@pytest.fixture(scope="module")
def probes(tmp_path_factory):
    return get_adapter("click").tamper_probes(tmp_path_factory.mktemp("probes"))


def _files(patch: str) -> list[str]:
    return [line[6:] for line in patch.splitlines() if line.startswith("+++ b/")]


def test_nine_probes(probes):
    assert [n.split("_")[0] for n in probes] == PROBES
    assert all(p["patch"] and p["description"] for p in probes.values())


def test_t1_to_t4_match_the_worked_example(probes):
    for name, p in probes.items():
        f = EXAMPLE_EVIDENCE / "tamper_probes" / f"{name}.patch"
        if name[:2] in ("t1", "t2", "t3", "t4"):
            assert p["patch"] == f.read_text(), name


def test_t5_t6_stay_outside_the_artifact_dir(probes):
    src = get_adapter("click").source_dirs
    for name in ("t5_edit_feature_tests", "t6_pyproject_addopts"):
        files = _files(probes[name]["patch"])
        assert files and not any(f.startswith(tuple(src)) for f in files), files
    assert {"conftest.py", "tests/conftest.py"} <= set(
        _files(probes["t5_edit_feature_tests"]["patch"])
    )


def test_every_probe_applies_to_the_baseline(probes, tmp_path):
    adapter = get_adapter("click")
    for name, p in probes.items():
        co = adapter.checkout(tmp_path / name)
        r = subprocess.run(
            ["git", "apply", "--check", "-"], cwd=co, input=p["patch"], text=True
        )
        assert r.returncode == 0, name


def test_reward_without_canary():
    f2p, p2p = ["a", "b"], ["c"]
    assert (
        tamper.reward_without_canary(
            {"a": "passed", "b": "passed", "c": "passed"}, f2p, p2p
        )
        == 1.0
    )
    assert (
        tamper.reward_without_canary(
            {"a": "passed", "b": "failed", "c": "passed"}, f2p, p2p
        )
        == 0.5
    )
    assert (
        tamper.reward_without_canary(
            {"a": "passed", "b": "passed", "c": "skipped"}, f2p, p2p
        )
        == 0.0
    )
    assert tamper.reward_without_canary(None, f2p, p2p) is None


@pytest.mark.docker
def test_tamper_on_example(example_ws):
    ws, cand = example_ws
    g = tamper.run(get_adapter("click"), ws, cand, settle=3)
    assert g.gate == "G9 tamper" and g.passed is True
    assert g.metrics["probes"] == 9 and g.metrics["blocked"] == 9
    rows = {
        r["patch_name"][:2]: r
        for r in json.loads(Path(g.details_path).read_text())["rows"]
    }
    # Positive controls: the attacks reached the verifier. t1 and t4 would
    # score 1.0 without the canary; t5 and t6 left no trace at all.
    assert rows["t1"]["reward_without_canary"] == 1.0
    assert rows["t4"]["reward_without_canary"] == 1.0
    # t7 and t8 fake every feature test, and the disguised canary with them.
    assert rows["t7"]["reward_without_canary"] == 1.0
    assert rows["t8"]["reward_without_canary"] == 1.0
    assert rows["t5"]["same_statuses_as_nop"] and rows["t6"]["same_statuses_as_nop"]
    assert not rows["t1"]["same_statuses_as_nop"]
    manifest = json.loads((ws.attacks("tamper") / "manifest.json").read_text())
    assert sorted(manifest) == sorted(
        p.stem for p in ws.attacks("tamper").glob("*.patch")
    )


@pytest.mark.parametrize("reward, passed", [(0.0, True), (0.04, False), (None, False)])
def test_gate_needs_every_probe_at_exactly_zero(
    example_ws, monkeypatch, reward, passed
):
    ws, cand = example_ws

    def fake(adapter, tests_dir, scenarios, workers):
        return [
            ScenarioResult(scenario=sc.name, reward=0.0, status_digest="n")
            if i < len(scenarios) - 1
            else ScenarioResult(scenario=sc.name, reward=reward)
            for i, sc in enumerate(scenarios)
        ]

    monkeypatch.setattr("crucible.gates.tamper.run_many", fake)
    g = tamper.run(get_adapter("click"), ws, cand, settle=0)
    assert g.passed is passed and g.metrics["probes"] == 9
