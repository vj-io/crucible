from crucible.adapters import get_adapter
from crucible.gates import novelty


def test_new_name_passes(example_ws):
    ws, cand = example_ws
    g = novelty.run(get_adapter("click"), cand, ws)
    assert g.passed and g.metrics["hits"] == 0 and g.metrics["probes"] == 1
    assert g.metrics["nearest_existing"]  # something for the judge to compare with


def test_existing_name_fails_at_both_refs(example_ws):
    ws, cand = example_ws
    cand.novelty_probes, cand.changed_symbols = ["Choice"], []
    g = novelty.run(get_adapter("click"), cand, ws)
    assert not g.passed
    import json

    probe = json.loads(open(g.details_path).read())["probes"][0]
    assert probe["baseline"]["count"] > 0 and probe["upstream_head"]["count"] > 0
    assert len(probe["baseline"]["first"]) == 5
    assert "Choice" in g.metrics["nearest_existing"]


def test_changed_symbols_are_searched_too(example_ws):
    ws, cand = example_ws
    cand.novelty_probes, cand.changed_symbols = ["ByteSize"], ["ParamType"]
    assert not novelty.run(get_adapter("click"), cand, ws).passed
