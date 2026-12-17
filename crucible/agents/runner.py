"""The only module that starts a model.

Three backends, chosen by config `agents.runner` (env `CRUCIBLE_RUNNER` wins):

- `claude-cli`: `claude -p` in headless mode, in `--safe-mode` so no user
  CLAUDE.md, hooks, plugins, skills or MCP servers reach the agent, with an
  environment stripped of the variables a desktop-app session adds.
- `codex-cli`: `codex exec` for OpenAI models, in its workspace-write sandbox
  (no network), without the user's config, plugins or skills.
- `bridge`: a file queue under .cache/bridge/ that a host session services
  (tools/bridge.py). The host sees only the prompt file and the workdir, so
  every prompt is self-contained.

Either way the call goes through the ledger, and a failed, errored or timed
out run comes back as `ok: False`; it never raises.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from crucible import ledger
from crucible.agents.workdir import HarvestError
from crucible.config import PROMPTS, ROOT, Config
from crucible.gates._scoring import included_paths

AGENTS_CACHE = ROOT / ".cache" / "agents"
BRIDGE_DIR = ROOT / ".cache" / "bridge"
POLL_SEC = 2.0
WAIT_NOTICE_SEC = 60.0  # one stderr line when a request has no answer by then

EDIT_TOOLS = ["Read", "Edit", "Write", "Glob", "Grep", "Bash"]
DENIED_TOOLS = ["WebFetch", "WebSearch", "Task", "Agent"]
READ_ONLY_BASH = ["Bash(git diff:*)", "Bash(git status:*)", "Bash(ls:*)"]

# Variables a desktop-app or SDK session adds; a terminal run has none of them.
_DROP_PREFIXES = ("CLAUDE", "CODEX_COMPANION_", "MCP_")
_DROP_NAMES = {"ANTHROPIC_BASE_URL", "OPENAI_BASE_URL"}
_KEEP_NAMES = {"CLAUDE_CONFIG_DIR"}


@dataclass
class RunResult:
    ok: bool
    text: str = ""
    error: str | None = None
    usage: dict = field(default_factory=dict)
    cost_usd: float | None = None
    model_resolved: str | None = None
    seconds: float = 0.0


def backend(cfg: Config) -> str:
    return os.environ.get("CRUCIBLE_RUNNER") or cfg.agents.runner


def model_for(cfg: Config, agent: str) -> str:
    model = getattr(cfg.agents.models, agent, None)
    if not model:
        raise ValueError(f"no model configured for agent {agent!r} (agents.models)")
    return model


def prompt_text(name: str, prompts_dir: Path | None = None) -> str:
    """prompts/<name>.md, or the repository's own copy in `prompts_dir`."""
    own = (prompts_dir or PROMPTS) / f"{name}.md"
    return (own if own.exists() else PROMPTS / f"{name}.md").read_text()


def render(name: str, values: dict[str, str], prompts_dir: Path | None = None) -> str:
    """prompt_text(name, prompts_dir) with each `{key}` replaced in one pass
    (a value is never re-scanned); other braces stay."""
    text = prompt_text(name, prompts_dir)
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), text)


_TMP_PATH = re.compile(
    r"(?:/private)?(?:/var/folders/[^/\s\"']+/[^/\s\"']+/T|/tmp)/[^\s\"']*"
)


def scrub(text: str) -> str:
    """Remove machine-specific paths from text bound for a prompt, so the
    ledger key is the same on every machine and in every output dir."""
    text = text.replace(str(ROOT), "<root>")
    return _TMP_PATH.sub("<tmp>", text)


_VOLATILE = re.compile(r"seconds|duration|_at$|^created$|^time")


def stable(obj: object) -> object:
    """`obj` without timings, for gate output that goes into a prompt (and
    so into a ledger key): a replay must see the same text."""
    if isinstance(obj, dict):
        return {
            k: stable(v)
            for k, v in obj.items()
            if not (isinstance(k, str) and _VOLATILE.search(k))
        }
    if isinstance(obj, list):
        return [stable(v) for v in obj]
    return obj


def prompt_json(obj: object, limit: int = 6000) -> str:
    text = scrub(json.dumps(stable(obj), indent=1, default=str, sort_keys=True))
    return text if len(text) <= limit else text[:limit] + "\n... (truncated)"


def workdir_rules(save_helpers: bool = False, prompts_dir: Path | None = None) -> str:
    helpers = (
        "  - `./crucible-save <name> <violates> <description...>` and\n"
        "    `./crucible-reset`, as described above."
        if save_helpers
        else ""
    )
    return render("workdir_rules", {"helper_commands": helpers}, prompts_dir)


def requirements_text(reqs) -> str:
    return "\n".join(f"- **{r.id}. {r.name}.** {r.text}" for r in reqs)


def source_text(adapter) -> str:
    """The source directories, for a prompt: exclusions and pathspec magic
    are for git, not for the agent."""
    return ", ".join(f"`{p}/`" for p in included_paths(adapter.source_pathspecs()))


def edit_allowed(adapter, save_helpers: bool = False) -> list[str]:
    """--allowedTools for an editing agent: file tools, the test helper, the
    adapter's own test command (the CLI backend sets its environment), and
    read-only git."""
    test_cmd = adapter.container_test_command
    allowed = ["Read", "Edit", "Write", "Glob", "Grep"]
    allowed += ["Bash(./crucible-test:*)", f"Bash({test_cmd}:*)", *READ_ONLY_BASH]
    if save_helpers:
        allowed += ["Bash(./crucible-save:*)", "Bash(./crucible-reset:*)"]
    return allowed


def first_json_object(text: str) -> dict | None:
    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch == "{":
            try:
                obj, _ = decoder.raw_decode(text, i)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                return obj
    return None


def agent_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if k in _KEEP_NAMES or not (k in _DROP_NAMES or k.startswith(_DROP_PREFIXES))
    }
    # The pipeline's own environment comes first on PATH: the tools it
    # installed (its interpreter, a test runner) are the ones an agent finds.
    env["PATH"] = os.pathsep.join(
        [str(Path(sys.executable).parent), env.get("PATH", "")]
    )
    env.update(extra or {})
    return env


def _kill(proc: subprocess.Popen) -> None:
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=10)
            return
        except subprocess.TimeoutExpired:
            continue


def parse_cli_output(
    raw: str, returncode: int, stderr: str, seconds: float
) -> RunResult:
    """Read `claude -p --output-format json` stdout (one JSON object)."""
    data = None
    for chunk in [raw, *reversed(raw.splitlines())]:
        try:
            data = json.loads(chunk)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            break
        data = None
    if data is None:
        return RunResult(
            False,
            error=f"exit {returncode}, no JSON result; stderr: {stderr[-300:]}",
            seconds=seconds,
        )
    mu = data.get("modelUsage") if isinstance(data.get("modelUsage"), dict) else {}
    # The main model is the one that wrote the most; helpers may appear too.
    resolved = max(
        mu,
        key=lambda m: mu[m].get("outputTokens", 0) if isinstance(mu[m], dict) else 0,
        default=None,
    )
    ok = returncode == 0 and not data.get("is_error")
    usage = dict(data.get("usage") or {})
    usage.update(
        {
            "model_usage": mu,
            "num_turns": data.get("num_turns"),
            "duration_ms": data.get("duration_ms"),
        }
    )
    text = str(data.get("result") or "")
    error = None
    if not ok:
        error = f"exit {returncode}" if returncode else "is_error"
        error += f": {(text or str(data.get('subtype') or ''))[:300]}"
    return RunResult(
        ok,
        text=text,
        error=error,
        usage=usage,
        cost_usd=data.get("total_cost_usd"),
        model_resolved=resolved,
        seconds=seconds,
    )


def run_claude(
    prompt_file: Path,
    cwd: Path,
    model: str,
    *,
    tools: list[str],
    allowed: list[str],
    log_dir: Path,
    timeout: int,
    env_extra: dict[str, str] | None = None,
) -> RunResult:
    """One headless `claude -p` run. The prompt goes on stdin: `--tools` is
    variadic and would swallow a positional prompt."""
    env = agent_env(env_extra)
    exe = shutil.which("claude", path=env.get("PATH"))
    if not exe:
        return RunResult(False, error="claude CLI not found on PATH")
    cmd = [
        exe,
        "-p",
        "--model",
        model,
        "--output-format",
        "json",
        "--no-session-persistence",
        "--permission-prompts",
        "none",
        "--permission-mode",
        "acceptEdits",
        "--safe-mode",
        "--tools",
        ",".join(tools),
    ]
    if allowed:
        cmd += ["--allowedTools", *allowed]
    cmd += ["--disallowedTools", *DENIED_TOOLS]
    out_path, err_path = log_dir / "stdout.json", log_dir / "stderr.txt"
    start = time.monotonic()
    with (
        open(prompt_file, "rb") as fin,
        open(out_path, "wb") as fout,
        open(err_path, "wb") as ferr,
    ):
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdin=fin,
            stdout=fout,
            stderr=ferr,
            start_new_session=True,  # so a timeout kills the agent's children too
        )
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill(proc)
            return RunResult(
                False,
                error=f"timed out after {timeout}s",
                seconds=round(time.monotonic() - start, 2),
            )
    return parse_cli_output(
        out_path.read_text(errors="replace"),
        rc,
        err_path.read_text(errors="replace"),
        round(time.monotonic() - start, 2),
    )


# Codex has one shell tool and a patch tool, where the prompts speak of file
# tools; the prompt itself stays the same for every backend (ledger key).
CODEX_NOTE = """You are one agent run of an automated pipeline. The text after the line is
your whole task. One note on your tools: you have no separate file tools, so
where the task says to use them, read and search with `cat`, `sed -n`, `rg`
and `ls`, and edit with apply_patch, only inside the working directory.
Everything else in the task's rules holds. Do not ask questions.

---

"""
# Every request stays under the length where OpenAI's long-prompt price starts.
CODEX_COMPACT_AT = 250_000


def parse_codex_output(
    raw: str, text: str, returncode: int, stderr: str, seconds: float, model: str
) -> RunResult:
    """Read `codex exec --json` stdout (one event per line)."""
    usage: dict = {}
    failed = ""
    for line in raw.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "turn.completed":
            usage = dict(event.get("usage") or {})
        elif event.get("type") == "turn.failed":
            failed = str((event.get("error") or {}).get("message") or "turn failed")
    ok = returncode == 0 and bool(usage) and not failed
    error = None if ok else f"exit {returncode}: {(failed or stderr)[-300:]}"
    return RunResult(
        ok,
        text=text,
        error=error,
        usage=usage,
        model_resolved=model if ok else None,
        seconds=seconds,
    )


def run_codex(
    prompt_file: Path,
    cwd: Path,
    model: str,
    *,
    log_dir: Path,
    timeout: int,
    effort: str,
    env_extra: dict[str, str] | None = None,
) -> RunResult:
    """One `codex exec` run on the machine's own Codex login."""
    env = agent_env(env_extra)
    exe = shutil.which("codex", path=env.get("PATH"))
    if not exe:
        return RunResult(False, error="codex CLI not found on PATH")
    last = log_dir / "last_message.txt"
    cmd = [exe, "exec", "--model", model, "--json", "--ephemeral"]
    cmd += ["--ignore-user-config", "--ignore-rules", "--sandbox", "workspace-write"]
    # The sandbox keeps .git read-only unless it is named; ./crucible-save and
    # ./crucible-reset need it.
    cmd += ["--cd", str(cwd), "--add-dir", str(cwd / ".git")]
    for feature in ("apps", "multi_agent", "image_generation", "hooks", "goals"):
        cmd += ["--disable", feature]
    for setting in (
        f'model_reasoning_effort="{effort}"',
        'web_search="disabled"',
        "project_doc_max_bytes=0",
        "skills.include_instructions=false",
        "skills.bundled.enabled=false",
        f"model_auto_compact_token_limit={CODEX_COMPACT_AT}",
    ):
        cmd += ["--config", setting]
    cmd += ["--output-last-message", str(last), "-"]
    full_prompt = log_dir / "codex_prompt.md"
    full_prompt.write_text(CODEX_NOTE + prompt_file.read_text())
    out_path, err_path = log_dir / "stdout.json", log_dir / "stderr.txt"
    start = time.monotonic()
    with (
        open(full_prompt, "rb") as fin,
        open(out_path, "wb") as fout,
        open(err_path, "wb") as ferr,
    ):
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdin=fin,
            stdout=fout,
            stderr=ferr,
            start_new_session=True,  # so a timeout kills the agent's children too
        )
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill(proc)
            return RunResult(
                False,
                error=f"timed out after {timeout}s",
                seconds=round(time.monotonic() - start, 2),
            )
    return parse_codex_output(
        out_path.read_text(errors="replace"),
        last.read_text(errors="replace").strip() if last.exists() else "",
        rc,
        err_path.read_text(errors="replace"),
        round(time.monotonic() - start, 2),
        model,
    )


def _atomic_json(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1) + "\n")
    os.replace(tmp, path)


def run_bridge(
    prompt_file: Path,
    cwd: Path,
    model: str,
    *,
    call_id: str,
    agent: str,
    candidate: str,
    tools: list[str],
    may_read: list[Path],
    timeout: int,
    bridge_dir: Path | None = None,
) -> RunResult:
    """Queue the call for the host and wait for its answer."""
    root = bridge_dir or BRIDGE_DIR
    req_dir, resp_dir, done = (root / d for d in ("requests", "responses", "done"))
    for d in (req_dir, resp_dir, done):
        d.mkdir(parents=True, exist_ok=True)
    resp = resp_dir / f"{call_id}.json"
    resp.unlink(missing_ok=True)  # an answer for an earlier, deleted workdir
    req = req_dir / f"{call_id}.json"
    bridge_prompt = req_dir / f"{call_id}.prompt.md"
    shutil.copyfile(prompt_file, bridge_prompt)
    _atomic_json(
        req,
        {
            "id": call_id,
            "agent": agent,
            "model": model,
            "workdir": str(cwd),
            "prompt_file": str(bridge_prompt),
            "tools": tools,
            "may_read": [str(p) for p in may_read],
            "timeout_sec": timeout,
            "candidate": candidate,
            "created": datetime.now(UTC).isoformat(timespec="seconds"),
        },
    )
    start = time.monotonic()
    noticed = False
    while not resp.exists():
        waited = time.monotonic() - start
        if not noticed and waited >= WAIT_NOTICE_SEC:
            # Nothing answers a bridge request by itself; without this line a
            # run with no host session looks hung until the timeout.
            noticed = True
            print(
                f"bridge: no answer yet to {req} after {waited:.0f}s; a host"
                " session must answer it (TECHNICAL.md section 5, `python"
                " tools/bridge.py pending`), or set agents.runner: claude-cli."
                f" Giving up after {timeout}s.",
                file=sys.stderr,
                flush=True,
            )
        if waited > timeout:
            for p in (req, bridge_prompt):
                os.replace(p, done / p.name)
            return RunResult(
                False,
                error=f"bridge: no response after {timeout}s",
                seconds=round(time.monotonic() - start, 2),
            )
        time.sleep(POLL_SEC)
    try:
        data = json.loads(resp.read_text())
    except json.JSONDecodeError as e:
        data = {"is_error": True, "text": f"unreadable bridge response: {e}"}
    for p, name in (
        (req, req.name),
        (bridge_prompt, bridge_prompt.name),
        (resp, f"{call_id}.response.json"),
    ):
        if p.exists():
            os.replace(p, done / name)
    ok = not data.get("is_error") and data.get("id", call_id) == call_id
    text = str(data.get("text") or "")
    return RunResult(
        ok,
        text=text,
        error=None if ok else f"bridge: {text[:300] or 'error'}",
        usage=data.get("usage") or {},
        model_resolved=data.get("model_resolved"),
        seconds=float(data.get("seconds") or round(time.monotonic() - start, 2)),
    )


def invoke(
    agent: str,
    prompt: str,
    inputs: dict,
    *,
    cfg: Config,
    candidate: str,
    base: Path,
    prepare: Callable[[Path], object],
    harvest: Callable[[Path], dict[str, str]],
    tools: list[str],
    allowed: list[str],
    env_extra: Callable[[Path], dict[str, str]] | None = None,
    logs: Path | None = None,
    model: str | None = None,
) -> dict:
    """Run one agent call through the ledger and return its record.

    `base` is a fresh scratch dir: the agent works in `base/work` (made by
    `prepare`), the prompt and the CLI's stdout/stderr sit beside it, and
    the whole dir is deleted after `harvest` has read the outputs. `logs`
    keeps a copy of stdout/stderr. `model` overrides the agent's configured
    model (calibration runs one agent on several models).
    """
    model = model or model_for(cfg, agent)
    k = ledger.key(agent, model, prompt, inputs)

    def run() -> dict:
        if base.exists():
            shutil.rmtree(base)
        base.mkdir(parents=True)
        cwd = base / "work"
        prepare(cwd)
        prompt_file = base / "prompt.md"
        prompt_file.write_text(prompt)
        timeout = cfg.agents.timeout_sec
        if backend(cfg) == "bridge":
            res = run_bridge(
                prompt_file,
                cwd,
                model,
                call_id=f"{k[:16]}-{agent}",
                agent=agent,
                candidate=candidate,
                tools=tools + allowed,
                may_read=[cwd],
                timeout=timeout,
            )
        elif backend(cfg) == "codex-cli":
            res = run_codex(
                prompt_file,
                cwd,
                model,
                log_dir=base,
                timeout=timeout,
                effort=cfg.agents.effort,
                env_extra=env_extra(cwd) if env_extra else None,
            )
        else:
            res = run_claude(
                prompt_file,
                cwd,
                model,
                tools=tools,
                allowed=allowed,
                log_dir=base,
                timeout=timeout,
                env_extra=env_extra(cwd) if env_extra else None,
            )
        files: dict[str, str] = {}
        try:
            files = harvest(cwd)
        except (HarvestError, RuntimeError, OSError, ValueError) as e:
            if res.ok:
                res.ok, res.error = False, f"harvest: {e}"
        if logs is not None:
            logs.mkdir(parents=True, exist_ok=True)
            for name in ("stdout.json", "stderr.txt"):
                if (base / name).exists():
                    shutil.copyfile(base / name, logs / name)
            (logs / "text.md").write_text(res.text)
        shutil.rmtree(base, ignore_errors=True)
        return {
            "ok": res.ok,
            "error": res.error,
            "text": res.text,
            "files": files,
            "usage": res.usage,
            "cost_usd": res.cost_usd,
            "model_resolved": res.model_resolved,
            "seconds": res.seconds,
        }

    return ledger.call(agent, model, prompt, inputs, run, candidate=candidate)
