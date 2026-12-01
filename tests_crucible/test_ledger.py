"""F17 ledger: record, replay, misses, and keys that ignore temp paths."""

from __future__ import annotations

import json

import pytest
from conftest import build_example_ws

from crucible import ledger
from crucible.adapters import get_adapter
from crucible.agents import judge, runner, solver
from crucible.config import load_config


def _out(text="hello", ok=True):
    return {
        "text": text,
        "files": {"a.patch": "diff"},
        "ok": ok,
        "error": None if ok else "boom",
        "usage": {"output_tokens": 3},
        "cost_usd": 0.5,
        "model_resolved": "claude-x",
    }


def test_record_then_replay_returns_the_same_output(tmp_path):
    calls = []
    rec = ledger.call(
        "setter",
        "opus",
        "p",
        {"slot": "s01"},
        lambda: calls.append(1) or _out(),
        ledger_dir=tmp_path,
        mode="record",
        candidate="click-s01",
    )
    assert calls == [1] and not rec["cached"]
    stored = json.loads((tmp_path / f"{rec['key']}.json").read_text())
    assert set(stored) == {
        "agent",
        "model",
        "model_resolved",
        "inputs_digest",
        "ok",
        "error",
        "output",
        "usage",
        "cost_usd",
        "seconds",
        "recorded_at",
        "candidate",
    }
    assert stored["candidate"] == "click-s01" and stored["model_resolved"] == "claude-x"

    def must_not_run():
        raise AssertionError("replay called the model")

    again = ledger.call(
        "setter",
        "opus",
        "p",
        {"slot": "s01"},
        must_not_run,
        ledger_dir=tmp_path,
        mode="replay",
    )
    assert (
        again["output"]
        == rec["output"]
        == {"text": "hello", "files": {"a.patch": "diff"}}
    )
    assert again["key"] == rec["key"] and again["cached"]


def test_replay_miss_raises(tmp_path):
    with pytest.raises(ledger.LedgerMiss, match="ledger miss in replay"):
        ledger.call(
            "judge", "opus", "p", {}, lambda: _out(), ledger_dir=tmp_path, mode="replay"
        )
    assert not list(tmp_path.iterdir())


def test_key_changes_with_any_part():
    base = ledger.key("a", "m", "p", {"x": 1, "y": [1, 2]})
    assert base == ledger.key("a", "m", "p", {"y": [1, 2], "x": 1})  # canonical JSON
    for other in (
        ledger.key("b", "m", "p", {"x": 1, "y": [1, 2]}),
        ledger.key("a", "n", "p", {"x": 1, "y": [1, 2]}),
        ledger.key("a", "m", "q", {"x": 1, "y": [1, 2]}),
        ledger.key("a", "m", "p", {"x": 2, "y": [1, 2]}),
    ):
        assert other != base


def test_record_reuses_success_and_reruns_failure(tmp_path):
    runs = []
    first = ledger.call(
        "a",
        "m",
        "p",
        {},
        lambda: runs.append(1) or _out(ok=False),
        ledger_dir=tmp_path,
        mode="record",
    )
    assert not first["ok"]
    second = ledger.call(
        "a",
        "m",
        "p",
        {},
        lambda: runs.append(2) or _out("ok"),
        ledger_dir=tmp_path,
        mode="record",
    )
    third = ledger.call(
        "a",
        "m",
        "p",
        {},
        lambda: runs.append(3) or _out("new"),
        ledger_dir=tmp_path,
        mode="record",
    )
    assert runs == [1, 2]  # the failure re-ran, the success was reused
    assert second["ok"] and third["output"]["text"] == "ok" and third["cached"]


def test_replay_returns_a_recorded_failure(tmp_path):
    ledger.call(
        "a", "m", "p", {}, lambda: _out(ok=False), ledger_dir=tmp_path, mode="record"
    )
    rec = ledger.call(
        "a", "m", "p", {}, lambda: _out(), ledger_dir=tmp_path, mode="replay"
    )
    assert not rec["ok"] and rec["error"] == "boom"


# --- agent level: a temp path never reaches the key --------------------------


@pytest.fixture
def fake_cli(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "LEDGER_DIR", tmp_path / "ledger")
    monkeypatch.setenv("CRUCIBLE_RUNNER", "claude-cli")
    monkeypatch.delenv("CRUCIBLE_MODE", raising=False)
    calls = []

    def fake_run_claude(prompt_file, cwd, model, **kw):
        calls.append(cwd)
        prompt = prompt_file.read_text()
        if prompt.startswith("# Blind solver"):
            (cwd / "src" / "click" / "solved.py").write_text("A = 1\n")
            return runner.RunResult(True, text="done")
        return runner.RunResult(True, text='{"scores": {}, "pass": false}')

    monkeypatch.setattr(runner, "run_claude", fake_run_claude)
    return calls


def test_solver_key_ignores_its_temp_workdir(tmp_path, fake_cli):
    """The solver's workdir is a fresh mkdtemp each time; the key must not
    move, so the second call comes from the ledger."""
    adapter, cfg = get_adapter("click"), load_config()
    ws, cand = build_example_ws(tmp_path / "ws")
    a = solver.run(adapter, cfg, ws, cand, 1)
    b = solver.run(adapter, cfg, ws, cand, 1)
    assert a["key"] == b["key"] and b["cached"] and len(fake_cli) == 1
    assert "+A = 1" in (ws.attacks("solver") / "sonnet-1.patch").read_text()


def test_judge_key_ignores_workspace_and_cache_paths(tmp_path, fake_cli, monkeypatch):
    """Same candidate content under two different work/ and .cache roots
    (a real run and `--out dist/replay`) gives one key."""
    adapter, cfg = get_adapter("click"), load_config()
    keys = []
    for root in ("one", "two"):
        monkeypatch.setattr(runner, "AGENTS_CACHE", tmp_path / root / "cache")
        ws, cand = build_example_ws(tmp_path / root / "work" / "click-bytesize-type")
        rec = judge.run(
            adapter,
            cfg,
            ws,
            cand,
            0,
            gates=f"- G1: pass (details {ws.root})".replace(str(ws.root), "<details>"),
            nearest="Choice",
            solver_failures="None.",
            survivors="None.",
        )
        keys.append(rec["key"])
        assert json.loads(ws.judge_file.read_text()) == {"scores": {}, "pass": False}
    assert keys[0] == keys[1] and len(fake_cli) == 1


def test_prompt_json_scrubs_paths_and_timings(tmp_path):
    a = runner.prompt_json({"path": f"{tmp_path}/x", "seconds": 1.5, "n": 1})
    b = runner.prompt_json({"path": "/tmp/other/x", "seconds": 9.0, "n": 1})
    assert a == b and "seconds" not in a
