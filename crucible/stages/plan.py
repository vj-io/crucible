"""F3: the variation planner. Deterministic: seeded from the config, no model
call. Fills slots so that the set the gates let through can still satisfy
the constraints in docs/TASK_TAXONOMY.md."""

from __future__ import annotations

import json
import random
from collections import Counter
from itertools import combinations, product

from crucible.config import Config, Dirs
from crucible.models import Slot

KINDS = ("new-public-api", "extension", "behaviour-change")
INTERACTING = ("paired", "cross-cutting")


def _generic_ideas(adapter) -> list[dict[str, str]]:
    """One open idea per subsystem when the adapter has no seed ideas."""
    return [
        {
            "name": f"{s.key}-feature",
            "subsystem": s.key,
            "change_kind": "extension",
            "depth": "paired",
            "text": f"a feature that changes {s.touches} (you propose it)",
        }
        for s in adapter.subsystems
    ]


def _score(picks: tuple[dict, ...]) -> tuple:
    kinds = Counter(p["change_kind"] for p in picks)
    interacting = sum(p["depth"] in INTERACTING for p in picks)
    valid = (
        all(kinds[k] for k in KINDS)
        and kinds["behaviour-change"] >= 2
        and interacting >= 3
    )
    return (valid, min(kinds[k] for k in KINDS), interacting)


def _choose(ideas: list[dict], subsystem_order: list[str], count: int, rng) -> list:
    by_sub: dict[str, list[dict]] = {}
    for idea in ideas:
        by_sub.setdefault(idea["subsystem"], []).append(idea)
    subs = [s for s in subsystem_order if s in by_sub]
    k = min(count, len(subs))
    options = [
        picks
        for chosen in combinations(subs, k)
        for picks in product(*(by_sub[s] for s in chosen))
    ]
    best = max(_score(p) for p in options)
    picks = list(rng.choice([p for p in options if _score(p) == best]))
    # More slots than subsystems: the rest come from unused ideas.
    rest = [i for i in ideas if i not in picks]
    rng.shuffle(rest)
    return picks + rest[: count - k]


def check(slots: list[Slot], ship_count: int) -> dict:
    """The taxonomy constraints on the planned slots, and how many of the
    possible shipped subsets of `ship_count` still satisfy them."""
    kinds = Counter(s.change_kind for s in slots)
    sizes = Counter(s.size for s in slots)
    interacting = sum(s.depth in INTERACTING for s in slots)
    checks = {
        "distinct_subsystems": len({s.subsystem for s in slots}) == len(slots),
        "all_change_kinds": all(kinds[k] for k in KINDS),
        "behaviour_change_slots>=2": kinds["behaviour-change"] >= 2,
        "interacting_slots>=3": interacting >= 3,
        "small_slots>=2": sizes["small"] >= 2,
        "large_slots>=2": sizes["large"] >= 2,
    }

    def subset_ok(sub: tuple[Slot, ...]) -> bool:
        ks = {s.change_kind for s in sub}
        return (
            len({s.subsystem for s in sub}) == len(sub)
            and all(k in ks for k in KINDS)
            and sum(s.depth in INTERACTING for s in sub) >= 2
            and any(s.size == "small" for s in sub)
            and any(s.size == "large" for s in sub)
        )

    n = min(ship_count, len(slots))
    subsets = list(combinations(slots, n))
    return {
        "slots": len(slots),
        "change_kinds": {k: kinds[k] for k in KINDS},
        "interacting_slots": interacting,
        "sizes": dict(sorted(sizes.items())),
        "checks": checks,
        "passed": all(checks.values()),
        "ship_subsets": {
            "size": n,
            "total": len(subsets),
            "satisfying": sum(subset_ok(s) for s in subsets),
        },
        "symbol_overlap": "checked on the setter's changed_symbols (G16 variation)",
    }


def plan(adapter, cfg: Config, count: int, dirs: Dirs | None = None) -> list[Slot]:
    """Fill `count` slots and write work/plan.json with the constraint check."""
    dirs = dirs or Dirs()
    rng = random.Random(cfg.seed)
    ideas = adapter.seed_ideas() if hasattr(adapter, "seed_ideas") else []
    picks = _choose(
        ideas or _generic_ideas(adapter),
        [s.key for s in adapter.subsystems],
        count,
        rng,
    )
    # Half small, half large: whichever slots fail, both sizes stay likely.
    sizes = ["small"] * (len(picks) // 2) + ["large"] * (len(picks) - len(picks) // 2)
    rng.shuffle(sizes)
    slots = [
        Slot(
            id=f"s{i + 1:02d}",
            subsystem=p["subsystem"],
            change_kind=p["change_kind"],
            depth=p["depth"],
            size=size,
            idea=f"{p['name']}: {p['text']}",
            avoid=[q["name"] for q in picks if q is not p],
        )
        for i, (p, size) in enumerate(zip(picks, sizes, strict=True))
    ]
    plan_check = check(slots, cfg.count)
    dirs.work.mkdir(parents=True, exist_ok=True)
    (dirs.work / "plan.json").write_text(
        json.dumps(
            {
                "repo": adapter.name,
                "seed": cfg.seed,
                "count": count,
                "slots": [s.model_dump() for s in slots],
                "plan_check": plan_check,
            },
            indent=1,
        )
        + "\n"
    )
    return slots


def load(dirs: Dirs) -> list[Slot]:
    raw = json.loads((dirs.work / "plan.json").read_text())
    return [Slot.model_validate(s) for s in raw["slots"]]
