#!/usr/bin/env python3
"""Service Crucible's agent bridge from a host session.

With `agents.runner: bridge`, each agent call becomes a request under
.cache/bridge/requests/: <id>.json (agent, model, workdir, prompt_file,
may_read, timeout_sec) and <id>.prompt.md. The host runs the call (working
directory = workdir, the prompt file as the whole instruction, the given
model) and answers it:

  python tools/bridge.py pending
      one JSON line per unanswered request: id, agent, model, workdir, prompt_file
  python tools/bridge.py respond <id> --text-file F [--model-resolved M]
                                      [--seconds S] [--error]
      writes responses/<id>.json atomically; the waiting runner picks it up

Standard library only, so the host can run it with any Python 3.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BRIDGE = Path(__file__).resolve().parent.parent / ".cache" / "bridge"


def pending(root: Path = BRIDGE) -> list[dict]:
    reqs = []
    for f in sorted((root / "requests").glob("*.json")):
        try:
            req = json.loads(f.read_text())
        except (json.JSONDecodeError, OSError):
            continue  # being written, or already moved to done/
        if not (root / "responses" / f"{req['id']}.json").exists():
            reqs.append(req)
    reqs.sort(key=lambda r: (r.get("created", ""), r["id"]))
    return [
        {k: r.get(k) for k in ("id", "agent", "model", "workdir", "prompt_file")}
        for r in reqs
    ]


def respond(
    call_id: str,
    text: str,
    *,
    model_resolved: str | None = None,
    seconds: float | None = None,
    error: bool = False,
    tokens: int | None = None,
    root: Path = BRIDGE,
) -> Path:
    if not (root / "requests" / f"{call_id}.json").exists():
        raise FileNotFoundError(f"no open request {call_id!r} in {root / 'requests'}")
    out = root / "responses" / f"{call_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(
        json.dumps(
            {
                "id": call_id,
                "model_resolved": model_resolved,
                "text": text,
                "is_error": error,
                "seconds": seconds,
                # The host reports one total for the whole agent run.
                "usage": {} if tokens is None else {"total_tokens": tokens},
            },
            indent=1,
        )
        + "\n"
    )
    os.replace(tmp, out)
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--dir", type=Path, default=BRIDGE, help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pending", help="list unanswered requests, one JSON line each")
    r = sub.add_parser("respond", help="answer one request")
    r.add_argument("id")
    r.add_argument("--text-file", type=Path, required=True)
    r.add_argument("--model-resolved")
    r.add_argument("--seconds", type=float)
    r.add_argument("--error", action="store_true", help="the call failed")
    r.add_argument("--tokens", type=int, help="total tokens the host reported")
    args = p.parse_args(argv)
    if args.cmd == "pending":
        for req in pending(args.dir):
            print(json.dumps(req))
        return 0
    try:
        out = respond(
            args.id,
            args.text_file.read_text(),
            model_resolved=args.model_resolved,
            seconds=args.seconds,
            error=args.error,
            tokens=args.tokens,
            root=args.dir,
        )
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 1
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
