"""F3 variation planner: deterministic, constraint-checked slots."""

from __future__ import annotations

import json

from crucible.adapters import get_adapter
from crucible.config import Dirs, load_config
from crucible.models import Slot
from crucible.stages import plan


def test_plan_eight_slots_satisfy_the_constraints(tmp_path):
    adapter, cfg = get_adapter("click"), load_config()
    slots = plan.plan(adapter, cfg, 8, Dirs(out=tmp_path))
    assert len(slots) == 8 and [s.id for s in slots] == [
        f"s{i:02d}" for i in range(1, 9)
    ]
    assert len({s.subsystem for s in slots}) == 8
    kinds = [s.change_kind for s in slots]
    assert {"new-public-api", "extension"} <= set(kinds)
    assert kinds.count("behaviour-change") >= 2
    assert sum(s.depth in ("paired", "cross-cutting") for s in slots) >= 3
    assert [s.size for s in slots].count("small") >= 2
    assert [s.size for s in slots].count("large") >= 2
    assert not any("ByteSize" in s.idea for s in slots)  # the worked example
    for s in slots:
        own = s.idea.split(":")[0]
        assert own not in s.avoid and len(s.avoid) == 7
    raw = json.loads((tmp_path / "work" / "plan.json").read_text())
    assert raw["plan_check"]["passed"] is True
    assert raw["plan_check"]["ship_subsets"]["total"] == 56
    assert (
        [Slot.model_validate(s) for s in raw["slots"]]
        == slots
        == plan.load(Dirs(out=tmp_path))
    )


def test_plan_is_deterministic_and_seeded(tmp_path):
    adapter, cfg = get_adapter("click"), load_config()
    a = plan.plan(adapter, cfg, 8, Dirs(out=tmp_path / "a"))
    b = plan.plan(adapter, cfg, 8, Dirs(out=tmp_path / "b"))
    assert a == b
    other = [
        plan.plan(
            adapter, cfg.model_copy(update={"seed": s}), 8, Dirs(out=tmp_path / str(s))
        )
        for s in range(1, 6)
    ]
    assert any(o != a for o in other)  # the seed matters


def test_plan_fewer_slots_than_subsystems(tmp_path):
    adapter, cfg = get_adapter("click"), load_config()
    slots = plan.plan(adapter, cfg, 5, Dirs(out=tmp_path))
    assert len(slots) == 5 and len({s.subsystem for s in slots}) == 5
    assert plan.check(slots, 5)["passed"] is True


def test_check_fails_a_bad_plan():
    slots = [
        Slot(
            id=f"s{i}",
            subsystem="param-types",
            change_kind="extension",
            depth="isolated",
            size="small",
        )
        for i in range(5)
    ]
    c = plan.check(slots, 5)
    assert c["passed"] is False
    assert c["checks"] == {
        "distinct_subsystems": False,
        "all_change_kinds": False,
        "behaviour_change_slots>=2": False,
        "interacting_slots>=3": False,
        "small_slots>=2": True,
        "large_slots>=2": False,
    }
    assert c["ship_subsets"]["satisfying"] == 0
