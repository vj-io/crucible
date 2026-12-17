#!/usr/bin/env python3
"""What the recorded model calls would cost at list price.

The bridge host (Claude Code) reported no cost, so the ledger holds none.
Its transcripts do hold the token usage of every request it sent. `extract`
reads those transcripts and keeps token counts only, per bridge request: no
text, no paths. `price` multiplies the counts by evidence/cost/prices.json.

    python tools/model_cost.py extract --transcripts DIR   # host machine only
    python tools/model_cost.py price                       # anyone
    python tools/model_cost.py price --check               # exit 1 if stale

evidence/cost/usage.json   token counts per request (written by extract)
evidence/cost/cost.json    the priced result (written by price); each repository
                           under portability/ gets its own line in its own root

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COST = ROOT / "evidence" / "cost"
KINDS = ("input", "cache_write", "cache_read", "output")
API = dict(
    zip(
        KINDS,
        (
            "input_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
            "output_tokens",
        ),
        strict=True,
    )
)
REQUEST = re.compile(r"/([\w.-]+)/\.cache/bridge/requests/([0-9a-f]{16}-\w+)\.prompt")
# Checkout folder of each recorded line -> the repository it built tasks for.
LINES = {
    "crucible-starter-kit": "click",
    "calib": "click",
    "jsoncpp": "jsoncpp",
    "zod": "zod",
}
EXPERIMENT = ROOT / "experiments" / "model_swap" / "ledger"


def usd(tokens: dict[str, int], rates: dict[str, float]) -> float:
    return sum(tokens.get(k, 0) * rates[k] for k in KINDS) / 1e6


def tier(prompt_tokens: int, limit: int) -> str:
    """A request's price tier: models with a long-prompt price charge it for
    the whole request once its prompt, cache included, passes the limit."""
    return "long" if prompt_tokens > limit else "standard"


def read_transcript(path: Path, limit: int) -> dict | None:
    """Token counts of one agent transcript, or None when it answered no
    bridge request. A message is written once per content block with the same
    id; the last line carries its final usage."""
    request, messages, effort = None, {}, None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if request is None and row.get("type") == "user":
                found = REQUEST.findall(json.dumps(row["message"]["content"]))
                if len(set(found)) != 1:
                    return None
                request = found[0]
            if row.get("type") == "assistant" and row["message"].get("usage"):
                messages[row["message"]["id"]] = row["message"]
                effort = row.get("effort") or effort
    if request is None:
        return None
    tiers: dict[str, Counter] = defaultdict(Counter)
    models: Counter = Counter()
    for m in messages.values():
        u = {k: m["usage"].get(v) or 0 for k, v in API.items()}
        if not any(u.values()):
            continue  # a local error notice, not a request
        tiers[tier(sum(u.values()) - u["output"], limit)].update(u)
        models[m["model"]] += 1
    if len(models) != 1:
        raise SystemExit(f"{path.name}: expected one model, found {dict(models)}")
    return {
        "folder": request[0],
        "id": request[1],
        "model": next(iter(models)),
        "effort": effort,
        "requests": sum(models.values()),
        "tokens": {t: dict(c) for t, c in sorted(tiers.items())},
    }


def ledger_records(*dirs: Path) -> dict[str, dict]:
    """{"<first 16 of key>-<agent>": record} of the given ledgers."""
    out = {}
    for d in dirs:
        for f in sorted(d.glob("*.json")):
            rec = json.loads(f.read_text())
            out[f"{f.stem[:16]}-{rec['agent']}"] = rec
    return out


def extract(transcripts: Path) -> list[dict]:
    limit = json.loads((COST / "prices.json").read_text())["long_prompt_tokens"]
    main_ledger = ledger_records(ROOT / "ledger")
    swap_ledger = ledger_records(EXPERIMENT)
    rows = []
    for f in sorted(transcripts.rglob("agent-*.jsonl")):
        row = read_transcript(f, limit)
        if row is None or row["folder"] not in LINES:
            continue
        rec = main_ledger.get(row["id"]) or swap_ledger.get(row["id"])
        line = "model_swap" if row["id"] in swap_ledger else LINES[row.pop("folder")]
        row.pop("folder", None)
        rows.append(
            {
                "line": line,
                "agent": row["id"].split("-", 1)[1],
                "candidate": rec["candidate"] if rec else None,
                **row,
            }
        )
    return sorted(rows, key=lambda r: (r["line"], r["id"], r["requests"]))


def shipped(line: str) -> list[str]:
    tasks = ROOT / "tasks" if line == "click" else ROOT / "portability" / line / "tasks"
    return sorted(d.name for d in tasks.iterdir() if (d / "task.toml").exists())


def row_usd(row: dict, prices: dict) -> float:
    rates = prices["models"][row["model"]]
    return sum(
        usd(tokens, rates.get("long", rates) if t == "long" else rates)
        for t, tokens in row["tokens"].items()
    )


def price(usage: list[dict], prices: dict) -> dict:
    def cost(row: dict) -> float:
        return row_usd(row, prices)

    def by_kind(rows: list[dict]) -> dict:
        out: Counter = Counter()
        for r in rows:
            rates = prices["models"][r["model"]]
            for t, tokens in r["tokens"].items():
                rate = rates.get("long", rates) if t == "long" else rates
                for k in KINDS:
                    out[k] += tokens.get(k, 0) * rate[k] / 1e6
        return {k: round(out[k], 2) for k in KINDS}

    def group(rows: list[dict], field: str) -> dict:
        out: dict[str, list[float]] = defaultdict(list)
        for r in rows:
            out[str(r[field])].append(cost(r))
        return {
            k: {"agent_runs": len(v), "usd": round(sum(v), 2)}
            for k, v in sorted(out.items())
        }

    lines = {}
    for line in ("click", "jsoncpp", "zod"):
        rows = [r for r in usage if r["line"] == line]
        forge = [r for r in rows if r["agent"] != "calibration"]
        calibration = [r for r in rows if r["agent"] == "calibration"]
        tasks = shipped(line)
        total = sum(map(cost, forge))
        own = sum(cost(r) for r in forge if r["candidate"] in tasks)
        lines[line] = {
            "tasks_shipped": len(tasks),
            "calls": len({r["id"] for r in forge}),
            "agent_runs": len(forge),
            "forge_usd": round(total, 2),
            "usd_per_shipped_task": round(total / len(tasks), 2),
            "usd_on_shipped_tasks_own_calls": round(own, 2),
            "calibration_usd": round(sum(map(cost, calibration)), 2),
            "by_agent": group(forge, "agent"),
            "by_model": group(forge, "model"),
            "by_token_kind": by_kind(forge),
            "by_candidate": group(forge, "candidate"),
            "calibration_by_model": group(calibration, "model"),
        }
    n = sum(v["tasks_shipped"] for v in lines.values())
    total = sum(v["forge_usd"] for v in lines.values())
    swap = [r for r in usage if r["line"] == "model_swap"]
    swap_out: dict[str, dict] = {}
    for r in swap:
        arm = swap_out.setdefault(f"{r['agent']} {r['model']}", {})
        arm[r["candidate"]] = round(arm.get(r["candidate"], 0) + cost(r), 4)
    return {
        "what": "List-price equivalent of the recorded model calls. Nothing was "
        "billed per token: the calls ran inside Claude Code, whose own system "
        "prompt and tool overhead is included. Retried runs are included. "
        "Docker time is not.",
        "prices": {k: prices[k] for k in ("source", "read_on", "unit")},
        "all_lines": {
            "tasks_shipped": n,
            "forge_usd": round(total, 2),
            "usd_per_shipped_task": round(total / n, 2),
        },
        "lines": lines,
        "model_swap_usd": swap_out,
    }


def _dump(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1) + "\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract", help="token counts from the host's transcripts")
    e.add_argument("--transcripts", type=Path, required=True)
    c = sub.add_parser("price", help="usage.json x prices.json")
    c.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    if args.cmd == "extract":
        rows = extract(args.transcripts)
        _dump(COST / "usage.json", rows)
        print(f"{len(rows)} agent runs, {len({r['id'] for r in rows})} calls")
        return 0
    out = price(
        json.loads((COST / "usage.json").read_text()),
        json.loads((COST / "prices.json").read_text()),
    )
    files = {COST / "cost.json": out}
    for line in ("jsoncpp", "zod"):
        files[ROOT / "portability" / line / "evidence/cost/cost.json"] = {
            **{k: out[k] for k in ("what", "prices")},
            "lines": {line: out["lines"][line]},
        }
    if args.check:
        stale = [
            f
            for f, v in files.items()
            if not f.exists() or json.loads(f.read_text()) != v
        ]
        print("stale: " + ", ".join(map(str, stale)) if stale else "ok")
        return int(bool(stale))
    for f, v in files.items():
        _dump(f, v)
    for line, v in out["lines"].items():
        print(line, v["forge_usd"], v["usd_per_shipped_task"], v["calibration_usd"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
