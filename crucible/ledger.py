"""F17: record and replay of every model call.

The key is the SHA-256 of the canonical JSON of {agent, model, prompt,
inputs}. Callers put only deterministic content in `prompt` and `inputs`
(slot, file contents, gate summaries), never temp paths, times or PIDs, so
a replay on another machine computes the same keys.

Record mode reuses an entry that succeeded (a resumed forge does not pay
twice for the same call) and re-runs one that failed. Replay mode returns
the stored entry, failed or not, and never calls a model.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from crucible.config import Dirs, ledger_mode

LEDGER_DIR: Path | None = None  # tests point this elsewhere; default ROOT/ledger


class LedgerMiss(KeyError):
    """Replay asked for a call the ledger does not hold."""


def canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def key(agent: str, model: str, prompt: str, inputs: dict) -> str:
    payload = {"agent": agent, "model": model, "prompt": prompt, "inputs": inputs}
    return hashlib.sha256(canonical(payload).encode()).hexdigest()


def path_for(k: str, ledger_dir: Path | None = None) -> Path:
    return (ledger_dir or LEDGER_DIR or Dirs().ledger) / f"{k}.json"


def call(
    agent: str,
    model: str,
    prompt: str,
    inputs: dict,
    run: Callable[[], dict],
    *,
    candidate: str | None = None,
    ledger_dir: Path | None = None,
    mode: str | None = None,
) -> dict:
    """Return the call's record: `output` {text, files}, `ok`, `error`,
    `usage`, `cost_usd`, `model_resolved`, `seconds`, plus `key` and
    `cached` (True when no model ran in this process).

    `run()` returns {text, files, ok, error, usage, cost_usd, model_resolved}.
    """
    k = key(agent, model, prompt, inputs)
    path = path_for(k, ledger_dir)
    mode = mode or ledger_mode()
    if path.exists():
        rec = json.loads(path.read_text())
        if mode == "replay" or rec.get("ok", True):
            return {**rec, "key": k, "cached": True}
    if mode == "replay":
        raise LedgerMiss(f"ledger miss in replay: {agent} {k[:16]}")
    start = time.monotonic()
    out = run()
    rec = {
        "agent": agent,
        "model": model,
        "model_resolved": out.get("model_resolved"),
        "inputs_digest": hashlib.sha256(canonical(inputs).encode()).hexdigest(),
        "ok": bool(out.get("ok", True)),
        "error": out.get("error"),
        "output": {"text": out.get("text", ""), "files": out.get("files", {})},
        "usage": out.get("usage") or {},
        "cost_usd": out.get("cost_usd"),
        "seconds": round(out.get("seconds") or time.monotonic() - start, 2),
        "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "candidate": candidate,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".tmp{os.getpid()}-{threading.get_ident()}")
    tmp.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
    os.replace(tmp, path)
    return {**rec, "key": k, "cached": False}
