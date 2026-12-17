"""The agent runner: CLI backend (with a fake `claude` on PATH), bridge
backend (with a fake host thread), helper scripts, and invoke()."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from conftest import EXAMPLE

from crucible import ledger
from crucible.adapters import get_adapter
from crucible.agents import runner
from crucible.agents.workdir import prepare_checkout, read_out, source_diff
from crucible.config import ROOT, load_config

FAKE_CLAUDE = r"""#!{python}
import json, os, sys, time
from pathlib import Path
log = {"argv": sys.argv[1:], "cwd": os.getcwd(), "stdin": sys.stdin.read(),
       "env": dict(os.environ)}
Path(os.environ["FAKE_LOG"]).write_text(json.dumps(log))
mode = os.environ.get("FAKE_MODE", "ok")
if mode == "sleep":
    time.sleep(60)
if os.environ.get("FAKE_WRITE"):
    rel, text = os.environ["FAKE_WRITE"].split("=", 1)
    p = Path(rel); p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a") as f: f.write(text)
print(json.dumps({"type": "result", "result": "done", "is_error": mode == "is_error",
                  "total_cost_usd": 0.01, "num_turns": 2, "duration_ms": 10,
                  "usage": {"input_tokens": 5, "output_tokens": 7},
                  "modelUsage": {"claude-haiku-x": {"outputTokens": 7},
                                 "claude-helper": {"outputTokens": 1}}}))
sys.exit(3 if mode == "exit" else 0)
"""


@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    exe = bindir / "claude"
    exe.write_text(FAKE_CLAUDE.replace("{python}", sys.executable))
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    log = tmp_path / "fake_log.json"
    monkeypatch.setenv("FAKE_LOG", str(log))
    # what a desktop-app session adds, and must not reach the agent
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_SIMPLE", "1")
    monkeypatch.setenv("CLAUDE_AGENT_SDK_VERSION", "9")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://sdk.invalid")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://sdk.invalid")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    return log


def _run(tmp_path, **kw):
    cwd = tmp_path / "cwd"
    cwd.mkdir(exist_ok=True)
    prompt = tmp_path / "prompt.md"
    prompt.write_text("PROMPT-TEXT on stdin")
    return runner.run_claude(
        prompt,
        cwd,
        "haiku",
        tools=runner.EDIT_TOOLS,
        allowed=["Read", "Bash(./crucible-test:*)"],
        log_dir=tmp_path,
        timeout=kw.pop("timeout", 30),
        env_extra={"PYTHONPATH": "/x/src"},
    )


def test_cli_flags_stdin_env_and_result(fake_claude, tmp_path):
    res = _run(tmp_path)
    log = json.loads(fake_claude.read_text())
    argv = log["argv"]
    assert res.ok and res.text == "done" and res.cost_usd == 0.01
    assert res.model_resolved == "claude-haiku-x"  # the main model, not the helper
    for flag in ("-p", "--safe-mode", "--no-session-persistence"):
        assert flag in argv
    pairs = {
        "--model": "haiku",
        "--output-format": "json",
        "--permission-prompts": "none",
        "--permission-mode": "acceptEdits",
        "--tools": "Read,Edit,Write,Glob,Grep,Bash",
    }
    for flag, value in pairs.items():
        assert argv[argv.index(flag) + 1] == value
    assert "Bash(./crucible-test:*)" in argv
    assert argv[argv.index("--disallowedTools") + 1 :] == runner.DENIED_TOOLS
    assert log["stdin"] == "PROMPT-TEXT on stdin"
    assert "PROMPT-TEXT on stdin" not in argv
    assert Path(log["cwd"]).resolve() == (tmp_path / "cwd").resolve()
    env = log["env"]
    for dropped in (
        "CLAUDECODE",
        "CLAUDE_CODE_SIMPLE",
        "CLAUDE_AGENT_SDK_VERSION",
        "ANTHROPIC_BASE_URL",
        "OPENAI_BASE_URL",
    ):
        assert dropped not in env, dropped
    assert env["CLAUDE_CONFIG_DIR"] == str(tmp_path / "cfg")
    assert env["PYTHONPATH"] == "/x/src"
    assert env["PATH"].split(os.pathsep)[0] == str(Path(sys.executable).parent)
    assert (tmp_path / "stdout.json").exists() and (tmp_path / "stderr.txt").exists()


@pytest.mark.parametrize("mode", ["is_error", "exit"])
def test_cli_failure_is_a_result_not_a_crash(fake_claude, tmp_path, monkeypatch, mode):
    monkeypatch.setenv("FAKE_MODE", mode)
    res = _run(tmp_path)
    assert not res.ok
    assert res.error.startswith("is_error" if mode == "is_error" else "exit 3")


def test_cli_timeout_kills_the_agent(fake_claude, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "sleep")
    start = time.monotonic()
    res = _run(tmp_path, timeout=1)
    assert not res.ok and "timed out after 1s" in res.error
    assert time.monotonic() - start < 20


def test_cli_missing_binary(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(runner.sys, "executable", str(tmp_path / "python"))
    assert _run(tmp_path).error == "claude CLI not found on PATH"


def test_scrub_and_stable_remove_machine_specific_text():
    text = f"{ROOT}/work/x /var/folders/ab/cd/T/crucible-solver-1/work /tmp/q/r"
    assert runner.scrub(text) == "<root>/work/x <tmp> <tmp>"
    assert runner.stable({"a": 1, "seconds": 2, "rows": [{"recorded_at": 3}]}) == {
        "a": 1,
        "rows": [{}],
    }


def test_first_json_object():
    assert runner.first_json_object('noise {"a": {"b": 1}} {"c": 2}') == {"a": {"b": 1}}
    assert runner.first_json_object("{not json} [1]") is None


# --- invoke: workdir, harvest, ledger, cleanup ------------------------------


@pytest.fixture
def adapter():
    return get_adapter("click")


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "LEDGER_DIR", tmp_path / "ledger")
    monkeypatch.setattr(runner, "AGENTS_CACHE", tmp_path / "agents")
    monkeypatch.setattr(runner, "BRIDGE_DIR", tmp_path / "bridge")
    monkeypatch.setattr(runner, "POLL_SEC", 0.05)
    monkeypatch.delenv("CRUCIBLE_MODE", raising=False)
    return tmp_path


def _invoke(adapter, base, inputs=None):
    cfg = load_config()
    return runner.invoke(
        "solver",
        "write a feature",
        inputs or {"n": 1},
        cfg=cfg,
        candidate="c1",
        base=base,
        prepare=lambda cwd: prepare_checkout(adapter, cwd),
        harvest=lambda cwd: {
            "solution.patch": source_diff(cwd, adapter.source_pathspecs())
        },
        tools=runner.EDIT_TOOLS,
        allowed=runner.edit_allowed(adapter),
        env_extra=adapter.host_env,
        logs=base.parent / "logs",
    )


def test_invoke_cli_harvests_records_and_cleans_up(
    fake_claude, isolated, adapter, monkeypatch
):
    monkeypatch.setenv("CRUCIBLE_RUNNER", "claude-cli")
    monkeypatch.setenv("FAKE_WRITE", "src/click/newmod.py=X = 1\n")
    base = isolated / "agents" / "c1" / "solver-1"
    rec = _invoke(adapter, base)
    assert rec["ok"] and not rec["cached"]
    patch = rec["output"]["files"]["solution.patch"]
    assert "+++ b/src/click/newmod.py" in patch and "+X = 1" in patch
    assert not base.exists()  # workdir deleted after harvest
    assert (base.parent / "logs" / "stdout.json").exists()
    stored = json.loads(ledger.path_for(rec["key"]).read_text())
    assert stored["model"] == "sonnet" and stored["model_resolved"] == "claude-haiku-x"
    assert stored["output"]["files"]["solution.patch"] == patch
    # the env the agent saw held a test var; the ledger must not
    assert "FAKE_LOG" not in ledger.path_for(rec["key"]).read_text()


def test_invoke_harvest_failure_is_an_agent_failure(
    fake_claude, isolated, adapter, monkeypatch
):
    monkeypatch.setenv("CRUCIBLE_RUNNER", "claude-cli")  # fake writes nothing
    cfg = load_config()
    base = isolated / "agents" / "c1" / "setter-0"

    def harvest(cwd):
        from crucible.agents.setter import harvest_task

        return harvest_task(adapter, cwd)

    rec = runner.invoke(
        "setter",
        "p",
        {},
        cfg=cfg,
        candidate="c1",
        base=base,
        prepare=lambda cwd: prepare_checkout(adapter, cwd),
        harvest=harvest,
        tools=runner.EDIT_TOOLS,
        allowed=[],
    )
    assert not rec["ok"] and rec["error"].startswith("harvest: missing crucible_out/")


# --- bridge -----------------------------------------------------------------


def _bridge_tool():
    spec = importlib.util.spec_from_file_location(
        "bridge_tool", ROOT / "tools" / "bridge.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fake_host(root: Path, seen: list, stop: threading.Event):
    """Answers every request the way the orchestrating session would:
    read the prompt, edit the workdir, respond through tools/bridge.py."""
    tool = _bridge_tool()
    while not stop.is_set():
        for req in tool.pending(root):
            seen.append(req)
            wd = Path(req["workdir"])
            assert Path(req["prompt_file"]).read_text() == "write a feature"
            (wd / "src" / "click" / "bridged.py").write_text("Y = 2\n")
            text = root / "answer.txt"
            text.write_text("done via bridge")
            tool.main(
                [
                    "--dir",
                    str(root),
                    "respond",
                    req["id"],
                    "--text-file",
                    str(text),
                    "--model-resolved",
                    "claude-sonnet-x",
                    "--seconds",
                    "1.5",
                ]
            )
        time.sleep(0.02)


def test_bridge_round_trip_with_fake_host(isolated, adapter, monkeypatch):
    monkeypatch.setenv("CRUCIBLE_RUNNER", "bridge")
    root = isolated / "bridge"
    seen: list = []
    stop = threading.Event()
    host = threading.Thread(target=_fake_host, args=(root, seen, stop), daemon=True)
    host.start()
    try:
        rec = _invoke(adapter, isolated / "agents" / "c1" / "solver-1")
    finally:
        stop.set()
        host.join(5)
    assert rec["ok"] and rec["output"]["text"] == "done via bridge"
    assert rec["model_resolved"] == "claude-sonnet-x" and rec["seconds"] == 1.5
    assert "+Y = 2" in rec["output"]["files"]["solution.patch"]
    (req,) = seen
    assert req["id"] == f"{rec['key'][:16]}-solver" and req["model"] == "sonnet"
    full = json.loads((root / "done" / f"{req['id']}.json").read_text())
    assert full["may_read"] == [req["workdir"]] and full["timeout_sec"] > 0
    assert sorted(p.name for p in (root / "done").iterdir()) == [
        f"{req['id']}.json",
        f"{req['id']}.prompt.md",
        f"{req['id']}.response.json",
    ]
    assert not list((root / "requests").iterdir())
    assert not list((root / "responses").iterdir())


def test_bridge_wait_notice_is_one_stderr_line_and_changes_no_record(
    isolated, adapter, monkeypatch, capsys
):
    monkeypatch.setenv("CRUCIBLE_RUNNER", "bridge")
    runs = []
    for notice in (0.0, 1e9):
        d = isolated / f"notice-{notice:g}"
        monkeypatch.setattr(runner, "WAIT_NOTICE_SEC", notice)
        monkeypatch.setattr(runner, "BRIDGE_DIR", d / "bridge")
        monkeypatch.setattr(ledger, "LEDGER_DIR", d / "ledger")
        stop = threading.Event()

        def slow_host(root=d / "bridge", stop=stop):
            # Let the request wait several polls before anyone answers it.
            while not stop.is_set() and not list(root.glob("requests/*.json")):
                time.sleep(0.02)
            time.sleep(0.3)
            _fake_host(root, [], stop)

        host = threading.Thread(target=slow_host, daemon=True)
        host.start()
        try:
            rec = _invoke(adapter, d / "agents" / "c1" / "solver-1")
        finally:
            stop.set()
            host.join(5)
        stored = json.loads(ledger.path_for(rec["key"]).read_text())
        stored.pop("recorded_at")
        notes = [ln for ln in capsys.readouterr().err.splitlines() if "bridge:" in ln]
        runs.append((rec["key"], stored, notes, d))
    (key_on, rec_on, notes_on, d_on), (key_off, rec_off, notes_off, _) = runs
    (line,) = notes_on
    assert str(d_on / "bridge" / "requests") in line and "TECHNICAL.md" in line
    assert notes_off == []
    assert rec_on["ok"] and key_on == key_off and rec_on == rec_off


def test_bridge_timeout_is_a_failure(isolated, adapter, monkeypatch):
    monkeypatch.setenv("CRUCIBLE_RUNNER", "bridge")
    cfg = load_config().model_copy(deep=True)
    cfg.agents.timeout_sec = 1
    start = time.monotonic()
    rec = runner.invoke(
        "judge",
        "judge this",
        {},
        cfg=cfg,
        candidate="c1",
        base=isolated / "agents" / "c1" / "judge-0",
        prepare=lambda cwd: cwd.mkdir(parents=True),
        harvest=lambda cwd: {},
        tools=[],
        allowed=[],
    )
    assert not rec["ok"] and "no response after 1s" in rec["error"]
    assert time.monotonic() - start < 4  # gave up at the configured timeout
    assert not list((isolated / "bridge" / "requests").iterdir())
    assert len(list((isolated / "bridge" / "done").iterdir())) == 2


def test_bridge_tool_pending_and_respond_cli(tmp_path, capsys):
    tool = _bridge_tool()
    (tmp_path / "requests").mkdir()
    req = {
        "id": "abc-judge",
        "agent": "judge",
        "model": "opus",
        "workdir": "/w",
        "prompt_file": "/p",
        "created": "2026-12-01T00:00:00+00:00",
    }
    (tmp_path / "requests" / "abc-judge.json").write_text(json.dumps(req))
    assert tool.main(["--dir", str(tmp_path), "pending"]) == 0
    line = json.loads(capsys.readouterr().out.strip())
    assert line == {
        k: req[k] for k in ("id", "agent", "model", "workdir", "prompt_file")
    }
    (tmp_path / "t.txt").write_text("{}")
    assert (
        tool.main(
            [
                "--dir",
                str(tmp_path),
                "respond",
                "abc-judge",
                "--text-file",
                str(tmp_path / "t.txt"),
                "--error",
            ]
        )
        == 0
    )
    resp = json.loads((tmp_path / "responses" / "abc-judge.json").read_text())
    assert resp == {
        "id": "abc-judge",
        "model_resolved": None,
        "text": "{}",
        "is_error": True,
        "seconds": None,
        "usage": {},
    }
    capsys.readouterr()
    assert tool.main(["--dir", str(tmp_path), "pending"]) == 0
    assert capsys.readouterr().out == ""  # answered requests are not pending
    assert (
        tool.main(
            [
                "--dir",
                str(tmp_path),
                "respond",
                "nope",
                "--text-file",
                str(tmp_path / "t.txt"),
            ]
        )
        == 1
    )


# --- helper scripts in the workdir ------------------------------------------


def test_save_and_reset_helpers(tmp_path, adapter):
    reference = (EXAMPLE / "solution" / "solution.patch").read_text()
    cwd = prepare_checkout(
        adapter, tmp_path / "w", patch=reference, save_kind="breaker"
    )
    types_py = cwd / "src" / "click" / "types.py"
    with_ref = types_py.read_text()
    r = subprocess.run(
        ["./crucible-save", "x1", "R1", "nothing"],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    assert r.returncode != 0 and "nothing to save" in r.stderr  # unchanged source
    types_py.write_text(with_ref.replace('name = "bytesize"', 'name = "bytes"'))
    (cwd / "src" / "click" / "extra.py").write_text("Z = 3\n")
    r = subprocess.run(
        ["./crucible-save", "r1_name", "R1", "wrong", "type", "name"],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    out = read_out(cwd)
    assert '+    name = "bytes"' in out["breaker/r1_name.patch"]
    assert "+Z = 3" in out["breaker/r1_name.patch"]
    assert json.loads(out["breaker/manifest.json"]) == {
        "r1_name": {
            "violates": "R1",
            "description": "wrong type name",
            "origin": "breaker",
        }
    }
    # the reference is back: same diff as before, extra file gone
    assert types_py.read_text() == with_ref
    assert not (cwd / "src" / "click" / "extra.py").exists()
    assert source_diff(cwd, adapter.source_pathspecs()) == reference
    types_py.write_text("broken")
    assert subprocess.run(["./crucible-reset"], cwd=cwd).returncode == 0
    assert types_py.read_text() == with_ref


def test_test_helper_runs_against_checkout_and_baseline(tmp_path, adapter):
    reference = (EXAMPLE / "solution" / "solution.patch").read_text()
    test = (EXAMPLE / "tests" / "test_bytesize_feature.py").read_text()
    cwd = prepare_checkout(
        adapter,
        tmp_path / "w",
        patch=reference,
        tests={"test_bytesize_feature.py": test},
    )
    target = f"{adapter.test_dir}/test_bytesize_feature.py"
    on_ref = subprocess.run(
        ["./crucible-test", target, "-q"], cwd=cwd, capture_output=True, text=True
    )
    assert on_ref.returncode == 0 and " passed" in on_ref.stdout, on_ref.stdout[-500:]
    on_base = subprocess.run(
        ["./crucible-test", "--baseline", target, "-q"],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    assert on_base.returncode == 1 and " failed" in on_base.stdout, on_base.stdout[
        -500:
    ]


FAKE_CODEX = r"""#!{python}
import json, os, sys
from pathlib import Path
argv = sys.argv[1:]
Path(os.environ["FAKE_LOG"]).write_text(
    json.dumps({"argv": argv, "cwd": os.getcwd(), "stdin": sys.stdin.read()}))
print("a log line that is not JSON")
print(json.dumps({"type": "thread.started", "thread_id": "x"}))
if os.environ.get("FAKE_MODE") == "refused":
    print(json.dumps({"type": "turn.failed", "error": {"message": "usage limit"}}))
    sys.exit(1)
Path(argv[argv.index("--output-last-message") + 1]).write_text("done\n")
print(json.dumps({"type": "turn.completed", "usage": {
    "input_tokens": 100, "cached_input_tokens": 60, "output_tokens": 7}}))
"""


@pytest.fixture
def fake_codex(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    exe = bindir / "codex"
    exe.write_text(FAKE_CODEX.replace("{python}", sys.executable))
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    log = tmp_path / "fake_log.json"
    monkeypatch.setenv("FAKE_LOG", str(log))
    prompt = tmp_path / "prompt.md"
    prompt.write_text("THE TASK")
    (tmp_path / "work").mkdir()

    def run():
        kw = {"log_dir": tmp_path, "timeout": 30, "effort": "medium"}
        return runner.run_codex(prompt, tmp_path / "work", "gpt-x", **kw)

    return run, log


def test_codex_flags_prompt_and_usage(fake_codex, tmp_path):
    run, log = fake_codex
    res = run()
    assert res.ok and res.text == "done" and res.model_resolved == "gpt-x"
    assert res.usage["cached_input_tokens"] == 60
    seen = json.loads(log.read_text())
    assert seen["stdin"].endswith("THE TASK")
    assert Path(seen["cwd"]).samefile(tmp_path / "work")
    argv = seen["argv"]
    assert argv[argv.index("--sandbox") + 1] == "workspace-write"
    assert argv[argv.index("--add-dir") + 1].endswith("work/.git")
    assert "--ignore-user-config" in argv
    assert 'model_reasoning_effort="medium"' in argv
    assert 'web_search="disabled"' in argv


def test_codex_refusal_is_a_result_not_a_crash(fake_codex, monkeypatch):
    run, _ = fake_codex
    monkeypatch.setenv("FAKE_MODE", "refused")
    res = run()
    assert not res.ok and "usage limit" in res.error and res.model_resolved is None
