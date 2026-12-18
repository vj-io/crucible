#!/usr/bin/env python3
"""Which cheaper model could take each job, and what a click task would cost.

Not a run: arithmetic on recorded calls, no model is called.

    PYTHONPATH=. python experiments/model_swap/roles.py          # writes the file
    PYTHONPATH=. python experiments/model_swap/roles.py --check  # exit 1 if stale

Writes evidence/role_swap_estimate.json.

Two methods, named per option in the output:

* measured_ratio (attack, repair): the role's recorded click spend times the
  cost ratio measured in this experiment (same input, one call per task). The
  ratio bundles the cheaper model's price, its effort setting and how much it
  wrote, and assumes later rounds scale the same way.
* list_price (the other jobs): the same recorded tokens priced at the cheaper
  model's list price. Nobody measured whether that model does the job.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict

from crucible.config import ROOT
from tools.model_cost import row_usd

EVIDENCE = ROOT / "evidence"
OUT = EVIDENCE / "role_swap_estimate.json"
MODELS = {
    "opus": "claude-opus-5-5",
    "sonnet": "claude-sonnet-5-5",
    "haiku": "claude-haiku-5-5",
}
OPTIONS = {
    "breaker": ("sonnet", "haiku"),
    "repair": ("sonnet", "haiku"),
    "judge": ("sonnet",),
    "setter": ("sonnet",),
    "ablator": ("haiku",),
    "solver": ("haiku",),
}
CHEAP = {"repair": "sonnet", "judge": "sonnet", "setter": "sonnet"}
CHEAP |= {"ablator": "haiku", "solver": "haiku"}
SCENARIOS = (
    ("Repair on Sonnet", {"repair": "sonnet"}),
    ("Also judge and setter on Sonnet, ablator and solver on Haiku", CHEAP),
    ("Also the attacker on Sonnet", CHEAP | {"breaker": "sonnet"}),
)


def _json(name: str) -> dict:
    return json.loads((EVIDENCE / name).read_text())


def build() -> dict:
    prices = _json("cost/prices.json")
    usage = [
        r
        for r in _json("cost/usage.json")
        if r["line"] == "click" and r["agent"] != "calibration"
    ]
    line = _json("cost/cost.json")["lines"]["click"]
    swap = _json("model_swap.json")
    solved = _json("calibration.json")["per_model"]
    n = line["tasks_shipped"]

    now: dict[str, float] = defaultdict(float)
    repriced: dict[tuple[str, str], float] = defaultdict(float)
    model: dict[str, set[str]] = defaultdict(set)
    for r in usage:
        now[r["agent"]] += row_usd(r, prices)
        model[r["agent"]].add(r["model"])
        for arm in OPTIONS[r["agent"]]:
            repriced[r["agent"], arm] += row_usd(r | {"model": MODELS[arm]}, prices)
    assert round(sum(now.values()), 2) == line["forge_usd"], (
        "usage and cost.json differ"
    )

    roles: dict[str, dict] = {}
    for role, arms in OPTIONS.items():
        (current,) = model[role]
        opts = {}
        for arm in arms:
            if role in ("breaker", "repair"):
                ratio = swap[role][arm]["usd"] / swap[role]["opus"]["usd"]
                usd = now[role] * ratio
                ok = swap["acceptable"][role][arm]
                quality = "measured: " + ("passes the rule" if ok else "fails the rule")
                method = {"method": "measured_ratio", "ratio": round(ratio, 4)}
            else:
                usd = repriced[role, arm]
                quality = "not measured"
                if role == "solver":
                    quality += (
                        "; calibration: the shipped tasks solved "
                        f"{solved[MODELS[arm]]['rate']} by {arm.title()}, "
                        f"{solved[current]['rate']} by the current model"
                    )
                method = {"method": "list_price"}
            opts[MODELS[arm]] = {
                "usd_per_shipped_task": round(usd / n, 2),
                **method,
                "quality": quality,
            }
            opts[MODELS[arm]]["_usd"] = usd
        roles[role] = {
            "now": {"model": current, "usd_per_shipped_task": round(now[role] / n, 2)},
            "options": opts,
        }

    scenarios = []
    for name, swaps in SCENARIOS:
        total = sum(
            roles[role]["options"][MODELS[swaps[role]]]["_usd"]
            if role in swaps
            else now[role]
            for role in OPTIONS
        )
        scenarios.append(
            {
                "name": name,
                "swaps": {role: MODELS[arm] for role, arm in swaps.items()},
                "usd_per_shipped_task": round(total / n, 2),
            }
        )
    for r in roles.values():
        for o in r["options"].values():
            del o["_usd"]
    # Positive control: the one measured swap must give model_swap.json's figure.
    assert (
        scenarios[0]["usd_per_shipped_task"] == swap["estimate"]["usd_per_shipped_task"]
    ), "repair-on-Sonnet estimate differs from evidence/model_swap.json"

    return {
        "what": "An estimate, not a run. Which cheaper Claude model could take each "
        "job of the click line, and what a shipped task would then cost at list "
        "price. Nothing was billed. Methods: see experiments/model_swap/roles.py.",
        "basis": "click line: every forge call, rejected candidates included and "
        f"calibration excluded, divided by the {n} shipped tasks",
        "sources": [
            "evidence/cost/usage.json",
            "evidence/cost/prices.json",
            "evidence/cost/cost.json",
            "evidence/model_swap.json",
            "evidence/calibration.json",
        ],
        "now_usd_per_shipped_task": line["usd_per_shipped_task"],
        "roles": roles,
        "scenarios": scenarios,
        "only_measured_equivalent": "repair on claude-sonnet-5-5",
    }


def main() -> int:
    text = json.dumps(build(), indent=1) + "\n"
    if "--check" in sys.argv[1:]:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run {sys.argv[0]}")
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
