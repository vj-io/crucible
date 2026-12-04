"""F18 calibration with a fake runner and fake scoring: the difficulty
mapping at its edges, distinct ledger keys per model and attempt, excluded
attempts, package writing the difficulty, replay reusing the calls, and the
stage's place in `crucible all`."""

from __future__ import annotations

import json
import subprocess
import threading
import tomllib
import types

import pytest
from conftest import EXAMPLE, build_example_ws

from crucible import cli, ledger
from crucible.adapters import get_adapter
from crucible.agents import runner
from crucible.config import Dirs, load_config
from crucible.gates._scoring import Row
from crucible.models import ScenarioResult
from crucible.stages import calibrate
from crucible.stages.package import package

ID = "click-bytesize-type"
SOLUTION = (EXAMPLE / "solution" / "solution.patch").read_text()
HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"


@pytest.mark.parametrize(
    ("solved", "evaluated", "planned", "label"),
    [
        (6, 6, 6, "easy"),
        (4, 6, 6, "easy"),  # exactly 2/3
        (3, 6, 6, "medium"),
        (2, 6, 6, "medium"),  # exactly 1/3
        (1, 6, 6, "hard"),
        (0, 6, 6, "hard"),
        (2, 3, 3, "easy"),
        (1, 3, 3, "medium"),
        (2, 3, 6, "easy"),  # half the planned attempts is enough
        (2, 2, 6, "unknown"),  # fewer than half is not
        (0, 0, 6, "unknown"),
    ],
)
def test_difficulty_edges(solved, evaluated, planned, label):
    assert calibrate.difficulty(solved, evaluated, planned) == label


def test_every_model_and_attempt_has_its_own_ledger_key():
    adapter, prompt, text = get_adapter("click"), "same prompt", "instruction"
    keys = {
        ledger.key(
            calibrate.AGENT, m, prompt, calibrate.call_inputs(adapter, text, m, n)
        )
        for m in (HAIKU, SONNET)
        for n in (1, 2, 3)
    }
    assert len(keys) == 6
    # Even under the forge's own agent name and model, the inputs alone keep
    # a calibration call apart from a G5 solver call.
    for n in (1, 2):
        forge_inputs = {
            "base_commit": adapter.base_commit,
            "instruction": text,
            "attempt": n,
        }
        cal_inputs = calibrate.call_inputs(adapter, text, SONNET, n)
        assert ledger.key("solver", SONNET, prompt, forge_inputs) != ledger.key(
            "solver", SONNET, prompt, cal_inputs
        )


class FakeSolver:
    """Haiku: attempt 1 solves, attempt 2 changes nothing, attempt 3 hits an
    infrastructure error. Sonnet solves every time."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.lock = threading.Lock()

    def __call__(self, prompt_file, cwd, model, **kw):
        with self.lock:
            self.calls.append(model)
            n = self.calls.count(model)
        # CLAUDE.md rule 6: the instruction, never the hidden tests.
        assert (cwd / "instruction.md").is_file()
        assert not (cwd / "tests" / "test_bytesize_feature.py").exists()
        if model == HAIKU and n == 3:
            return runner.RunResult(False, error="usage limit reached")
        if model == SONNET or n == 1:
            subprocess.run(
                ["git", "apply", "-"], cwd=cwd, input=SOLUTION, text=True, check=True
            )
        return runner.RunResult(True, text="done", model_resolved=model)


def fake_scores(adapter, ws, kind):
    return [
        Row(
            p.stem,
            {},
            ScenarioResult(
                scenario=f"{kind}:{p.stem}",
                reward=1.0 if "class ByteSize" in p.read_text() else 0.0,
            ),
        )
        for p in sorted(ws.attacks(kind).glob("*.patch"))
    ]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "LEDGER_DIR", tmp_path / "ledger")
    monkeypatch.setattr(runner, "AGENTS_CACHE", tmp_path / "agents")
    monkeypatch.setenv("CRUCIBLE_RUNNER", "claude-cli")
    monkeypatch.delenv("CRUCIBLE_MODE", raising=False)
    monkeypatch.setattr(calibrate, "CALLS_IN_PARALLEL", 1)  # attempts in order
    monkeypatch.setattr(calibrate, "score_patches", fake_scores)
    solver = FakeSolver()
    monkeypatch.setattr(runner, "run_claude", solver)
    dirs = Dirs(out=tmp_path / "out")
    ws, cand = build_example_ws(dirs.work / ID)
    cand.status = "shipped"
    ws.save(cand)
    cfg = load_config().model_copy(
        update={
            "calibration": load_config().calibration.model_copy(
                update={"models": [HAIKU, SONNET], "attempts": 3}
            )
        }
    )
    return types.SimpleNamespace(dirs=dirs, cfg=cfg, solver=solver, tmp=tmp_path)


def test_calibrate_rows_rates_and_exclusions(env):
    summary = calibrate.calibrate(get_adapter("click"), env.cfg, env.dirs)
    assert env.solver.calls == [HAIKU] * 3 + [SONNET] * 3
    cal = calibrate.load(env.dirs, ID)
    rows = {(r["model"], r["attempt"]): r for r in cal["rows"]}
    assert len(rows) == 6 and len({r["ledger_key"] for r in cal["rows"]}) == 6
    # No change to the source is the model's own outcome: counted, unsolved.
    assert rows[HAIKU, 2]["excluded"] is None and not rows[HAIKU, 2]["solved"]
    # An infrastructure failure leaves the denominator, and is counted.
    assert "usage limit" in rows[HAIKU, 3]["excluded"]
    assert cal["per_model"] == {
        HAIKU: {"solved": 1, "evaluated": 2, "rate": "1/2"},
        SONNET: {"solved": 3, "evaluated": 3, "rate": "3/3"},
    }
    assert cal["overall"]["rate"] == "4/5" and cal["excluded"] == 1
    assert cal["difficulty"] == "easy"
    assert summary["tasks"][ID]["difficulty"] == "easy"
    assert summary["difficulty_counts"]["easy"] == 1
    assert summary["calls"][HAIKU]["calls"] == 3
    assert json.loads((env.dirs.evidence / "calibration.json").read_text()) == summary


def test_replay_reuses_the_calibration_calls(env, monkeypatch):
    calibrate.calibrate(get_adapter("click"), env.cfg, env.dirs)
    first = calibrate.load(env.dirs, ID)
    monkeypatch.setenv("CRUCIBLE_MODE", "replay")

    def no_model(*args, **kw):
        raise AssertionError("replay started a model")

    monkeypatch.setattr(runner, "run_claude", no_model)
    calibrate.calibrate(get_adapter("click"), env.cfg, env.dirs)
    assert calibrate.load(env.dirs, ID) == first


def test_package_writes_the_measured_difficulty(env):
    calibrate.calibrate(get_adapter("click"), env.cfg, env.dirs)
    (task,) = package(get_adapter("click"), env.cfg, env.dirs)
    meta = tomllib.loads((task / "task.toml").read_text())["metadata"]
    assert meta["difficulty"] == "easy"
    src = meta["difficulty_source"]
    assert "4/5" in src and f"{HAIKU} 1/2" in src and f"{SONNET} 3/3" in src
    assert "3 per model" in src
    cert = json.loads((task / "certificate.json").read_text())
    assert cert["difficulty"] == "easy"
    assert cert["solve_rates"] == {HAIKU: "1/2", SONNET: "3/3"}
    assert len(cert["calibration"]["ledger_keys"]) == 6


def test_package_without_calibration_says_unknown(env):
    (task,) = package(get_adapter("click"), env.cfg, env.dirs)
    meta = tomllib.loads((task / "task.toml").read_text())["metadata"]
    assert meta["difficulty"] == "unknown"
    assert "not calibrated" in meta["difficulty_source"]


def test_total_sums_rates_over_tasks():
    assert calibrate.total([{HAIKU: "1/3", SONNET: "3/3"}, {HAIKU: "2/2"}]) == {
        HAIKU: "3/5",
        SONNET: "3/3",
    }


@pytest.mark.parametrize("enabled", [True, False])
def test_all_calibrates_after_forge_and_before_package(monkeypatch, tmp_path, enabled):
    order: list[str] = []
    cfg = load_config()
    cfg = cfg.model_copy(
        update={"calibration": cfg.calibration.model_copy(update={"enabled": enabled})}
    )
    monkeypatch.setattr(cli, "load_config", lambda: cfg)
    monkeypatch.setattr(cli, "_plan", lambda *a: order.append("plan"))
    monkeypatch.setattr(cli, "_forge", lambda *a: order.append("forge") or 0)

    def step(name, ret=None):
        return lambda *a, **kw: order.append(name) or ret

    stages = {
        "baseline": types.SimpleNamespace(run=step("baseline", {})),
        "calibrate": types.SimpleNamespace(calibrate=step("calibrate", {"tasks": {}})),
        "package": types.SimpleNamespace(
            package=step("package", []), set_gates=step("set_gates", [])
        ),
        "report": types.SimpleNamespace(report=step("report", {})),
    }
    monkeypatch.setattr(cli, "_stage", lambda name: stages[name])
    assert cli.main(["all", "--no-harbor", "--out", str(tmp_path)]) == 0
    expected = ["baseline", "plan", "forge", "package", "set_gates", "report"]
    if enabled:
        expected.insert(3, "calibrate")
    assert order == expected


def test_a_task_the_set_gate_will_drop_is_not_calibrated(env):
    # A second shipped candidate that changes the same symbol, planned later:
    # package's G16 drops it, so calibration must not ask the ledger for it.
    ws, cand = build_example_ws(env.dirs.work / "click-bytesize-copy")
    cand.id = "click-bytesize-copy"
    cand.status = "shipped"
    cand.slot = cand.slot.model_copy(update={"id": "s99"})
    ws.save(cand)
    summary = calibrate.calibrate(get_adapter("click"), env.cfg, env.dirs)
    assert list(summary["tasks"]) == [ID]
    assert len(env.solver.calls) == 6
    assert calibrate.load(env.dirs, "click-bytesize-copy") is None
