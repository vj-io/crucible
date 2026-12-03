"""G1-G3 list derivation: pure classification, then the worked example in
Docker with one negative control per gate."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from crucible.adapters import get_adapter
from crucible.adapters.python_lang import in_modules
from crucible.models import ScenarioResult
from crucible.stages.lists import classify, derive_lists

F = "tests.test_x_feature::test_r1_a"
C = "tests.test_zz_canary_abc123::test_canary_abc123_must_fail"
U = "tests.test_basic::test_up"
STEMS = {"test_x_feature"}
CANARY = "test_zz_canary_abc123"


def is_feature(test_id: str) -> bool:
    return in_modules(test_id, STEMS)


def is_canary(test_id: str) -> bool:
    return in_modules(test_id, {CANARY})


def runs(n: int, **statuses: str) -> list[dict[str, str]]:
    return [dict(statuses) for _ in range(n)]


def clean() -> tuple[list[dict], list[dict]]:
    base = runs(3, **{F: "failed", C: "failed", U: "passed"})
    solved = runs(3, **{F: "passed", C: "failed", U: "passed"})
    return base, solved


def test_in_modules_matches_file_stem_and_test_classes():
    assert in_modules("tests.test_x_feature::test_a", STEMS)
    assert in_modules("tests.test_x_feature.TestGroup::test_a", STEMS)
    assert not in_modules("tests.test_x::test_feature_a", STEMS)


def test_clean_task_passes_all_three():
    d = classify(*clean(), is_feature, is_canary)
    assert d["fail_to_pass"] == [F] and d["pass_to_pass"] == [U]
    assert d["canary"] == [C]
    assert d["problems"] == {"G1": [], "G2": [], "G3": []}


@pytest.mark.parametrize("status", ["passed", "error", "skipped"])
def test_g1_feature_test_must_fail_at_baseline(status):
    base, solved = clean()
    base[1][F] = status
    d = classify(base, solved, is_feature, is_canary)
    assert d["problems"]["G1"] and F in d["problems"]["G1"][0]
    assert d["fail_to_pass"] == []


def test_g1_feature_test_must_pass_with_solution():
    base, solved = clean()
    solved[2][F] = "failed"
    assert classify(base, solved, is_feature, is_canary)["problems"]["G1"]


def test_g1_canary_must_fail_everywhere():
    base, solved = clean()
    solved[0][C] = "passed"
    assert (
        "canary did not fail"
        in classify(base, solved, is_feature, is_canary)["problems"]["G1"][0]
    )
    base, solved = clean()
    for r in base + solved:
        del r[C]
    assert (
        "no canary"
        in classify(base, solved, is_feature, is_canary)["problems"]["G1"][0]
    )


def test_g2_regression_named_and_excusable():
    base, solved = clean()
    solved[0][U] = "failed"
    d = classify(base, solved, is_feature, is_canary)
    assert len(d["problems"]["G2"]) == 1 and U in d["problems"]["G2"][0]
    d = classify(base, solved, is_feature, is_canary, excused={U})
    assert d["problems"]["G2"] == [] and d["expected_changes"] == [U]
    assert U not in d["pass_to_pass"]


def test_g3_nondeterminism_vs_inherent_flake():
    base, solved = clean()
    solved[1][U] = "failed"  # stable at baseline, flaky with the solution
    assert classify(base, solved, is_feature, is_canary)["problems"]["G3"]
    base, solved = clean()
    base[1][U] = "failed"  # flaky before the solution: excluded and listed
    solved[1][U] = "failed"
    d = classify(base, solved, is_feature, is_canary)
    assert d["flaky"] == [U] and U not in d["pass_to_pass"]
    assert d["problems"] == {"G1": [], "G2": [], "G3": []}


# ---------------------------------------------------------------- Docker


def _verdicts(gates):
    return {g.gate.split()[0]: g.passed for g in gates}


@pytest.mark.docker
def test_example_lists_recomputed(example_ws):
    ws, cand = example_ws
    expected = {
        k: (ws.tests / f"{k}.json").read_text()
        for k in ("fail_to_pass", "pass_to_pass", "canary")
    }
    gates = derive_lists(get_adapter("click"), ws, cand)
    assert _verdicts(gates) == {"G1": True, "G2": True, "G3": True}
    m = {k: v for g in gates for k, v in g.metrics.items()}
    assert (m["fail_to_pass"], m["pass_to_pass"], m["canary"]) == (25, 2434, 1)
    assert m["flaky_upstream"] == 0
    for k, text in expected.items():  # byte-identical to the kit's lists
        assert (ws.tests / f"{k}.json").read_text() == text
    assert ws.load().pass_to_pass_count == 2434


@pytest.mark.docker
def test_g1_negative_control_feature_test_passing_at_baseline(example_ws):
    ws, cand = example_ws
    f = ws.feature_dir / cand.feature_test_file
    f.write_text(f.read_text() + "\n\ndef test_r1_always():\n    pass\n")
    gates = derive_lists(get_adapter("click"), ws, cand)
    assert _verdicts(gates)["G1"] is False
    d = json.loads(Path(gates[0].details_path).read_text())
    assert any("test_r1_always" in p for p in d["problems"]["G1"])
    assert not (ws.tests / "fail_to_pass.json").exists()
    assert ws.load().fail_to_pass == []


@pytest.mark.docker
def test_g2_negative_control_solution_breaks_one_upstream_test(example_ws, tmp_path):
    ws, cand = example_ws
    adapter = get_adapter("click")
    co = adapter.git_checkout(tmp_path / "co")
    subprocess.run(["git", "apply", str(ws.solution)], cwd=co, check=True)
    # A heavy standard-library import: click's light-imports test forbids it.
    types_py = co / adapter.source_dirs[0] / "types.py"
    head, sep, rest = types_py.read_text().partition("\n\n")  # after __future__
    types_py.write_text(head + sep + "import fractions  # noqa: F401\n" + rest)
    subprocess.run(["git", "add", "-A"], cwd=co, check=True)
    patch = subprocess.run(
        ["git", "diff", "--cached"], cwd=co, check=True, capture_output=True, text=True
    ).stdout
    ws.solution.write_text(patch)
    gates = derive_lists(adapter, ws, cand)
    assert _verdicts(gates) == {"G1": True, "G2": False, "G3": True}
    d = json.loads(Path(gates[0].details_path).read_text())
    assert len(d["problems"]["G2"]) == 1
    assert "light_imports" in d["problems"]["G2"][0]


# ------------------------------------------- derive_lists with a stub sandbox


def _stub(monkeypatch, cand, solved_up: str):
    """run_many stand-in: the example's feature tests fail at baseline and
    pass with the solution; one upstream test gets `solved_up`."""
    feat = [
        f"tests.test_bytesize_feature::{t.split('::')[1]}" for t in cand.fail_to_pass
    ]
    canary = cand.canary[0]

    def fake(adapter, tests_dir, scenarios, workers):
        out = []
        for sc in scenarios:
            solved = sc.patch is not None
            st = {t: "passed" if solved else "failed" for t in feat}
            st.update({canary: "failed", U: solved_up if solved else "passed"})
            out.append(ScenarioResult(scenario=sc.name, statuses=st, status_digest="x"))
        return out

    monkeypatch.setattr("crucible.stages.lists.run_many", fake)


def test_expected_changes_excuse_only_behaviour_change(example_ws, monkeypatch):
    ws, cand = example_ws
    expected = sorted(cand.fail_to_pass)
    _stub(monkeypatch, cand, solved_up="failed")
    cand.expected_changes = [{"test": U, "why": "the default changed"}]
    gates = derive_lists(get_adapter("click"), ws, cand)
    assert _verdicts(gates) == {"G1": True, "G2": False, "G3": True}
    d = json.loads(Path(gates[0].details_path).read_text())
    assert any("expected_changes ignored" in p for p in d["problems"]["G2"])
    assert not (ws.tests / "fail_to_pass.json").exists() and ws.load().canary == []

    cand.change_kind = "behaviour-change"
    gates = derive_lists(get_adapter("click"), ws, cand)
    assert _verdicts(gates) == {"G1": True, "G2": True, "G3": True}
    assert json.loads((ws.tests / "pass_to_pass.json").read_text()) == []
    assert ws.load().fail_to_pass == expected and len(expected) == 25


def test_expected_changes_accept_pytest_node_ids(example_ws, monkeypatch):
    # Setters name tests as pytest prints them; the lists use JUnit ids.
    ws, cand = example_ws
    _stub(monkeypatch, cand, solved_up="failed")
    module, name = U.split("::")
    node_id = module.replace(".", "/") + ".py::" + name
    cand.change_kind = "behaviour-change"
    cand.expected_changes = [{"test": node_id, "why": "the default changed"}]
    gates = derive_lists(get_adapter("click"), ws, cand)
    assert _verdicts(gates) == {"G1": True, "G2": True, "G3": True}


# ------------------------------------------------------------- canary naming


def test_canary_looks_like_a_feature_test_and_avoids_taken_names():
    from crucible.verifier import canary_file_name, canary_tests, render_canary

    click = get_adapter("click")
    name = canary_file_name(click, "abc123")
    assert name.startswith("test_") and name.endswith("_feature.py")
    assert canary_file_name(click, "abc123", {name}) != name
    tests = canary_tests("abc123")
    assert len({n for n, _ in tests}) == 1
    text = render_canary(click, "abc123")
    assert "canary" not in name + text and text.startswith("import click\n")
    for fn, attr in tests:
        assert (
            f"def {fn}():" in text and f'"{attr}"' in text and fn.startswith("test_r")
        )
