"""verify(): the code paths, with fakes for the gate functions.

The fakes return the worked example's own recorded rewards (local_gate.json),
so a wrong workspace view (missing patches, wrong directory) changes what
they report. Real Docker runs of the gates are tested by the gate modules.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from conftest import EXAMPLE_EVIDENCE
from test_report import REAL, SYNTH, build_tree

from crucible.config import load_config
from crucible.models import GateResult
from crucible.stages import verify as V
from crucible.stages.report import report

LOCAL = {
    r["scenario"].split(":", 1)[-1]: r
    for r in json.loads((EXAMPLE_EVIDENCE / "local_gate.json").read_text())["results"]
}


def _g(name, group, passed, **m):
    return GateResult(gate=name, group=group, priority="must", passed=passed, metrics=m)


def _score(ws, kind):
    rows = []
    for p in sorted(ws.attacks(kind).glob("*.patch")):
        r = LOCAL[p.stem]
        rows.append({"name": p.stem, "reward": r["reward"], "applied": True})
    return rows


class Fakes:
    def __init__(self, tamper_reward=0.0, boom=False):
        self.calls = []
        self.tamper_reward = tamper_reward
        self.boom = boom
        self.cross_args = None
        self.equivalent = []

    def module(self, key):
        return SimpleNamespace(run=getattr(self, f"_{key}"))

    def _pregate(self, adapter, ws, cand, runs):
        assert (ws.tests / "fail_to_pass.json").exists()
        assert not (ws.tests / "Dockerfile").exists()
        rows = [{"scenario": "nop", "reward": 0.0}] + [
            {"scenario": f"oracle#{i + 1}", "reward": 1.0} for i in range(runs)
        ]
        ws.write_gate_details("pregate", {"rows": rows})
        return [_g("P0 nop", "sound", True), _g("G4 oracle", "solvable", True)]

    def _mutation(self, adapter, ws, cand, cfg, equivalent=None):
        self.equivalent.append(equivalent)
        if self.boom:
            raise RuntimeError("docker is gone")
        return _g("G7 mutation", "strict", True, score=0.9, total=40)

    def _ablation(self, adapter, ws, cand):
        ws.write_gate_details("ablation", {"patches": _score(ws, "ablation")})
        return _g("G6 ablation", "strict", True)

    def _breaker(self, adapter, ws, cand, min_patches):
        rows = _score(ws, "breaker")
        ws.write_gate_details("breaker", {"patches": rows})
        return _g("G8 breaker", "strict", len(rows) >= min_patches)

    def _tamper(self, adapter, ws, cand, settle):
        n = len(list(ws.attacks("tamper").glob("*.patch")))
        return _g(
            "G9 tamper",
            "strict",
            self.tamper_reward == 0.0,
            probes=n,
            blocked=n if self.tamper_reward == 0.0 else 0,
        )

    def _second_solution(self, adapter, ws, cand):
        n = len(list(ws.attacks("solver").glob("*.patch")))
        return _g("G5 second solution", "solvable", n > 0, patches=n, independent=n)

    def _cross_task(self, adapter, workspaces, dirs):
        self.cross_args = [w.load().id for w in workspaces]
        return _g("G15 cross-task", "distinct", True, pairs=2)


@pytest.fixture
def tree(tmp_path, monkeypatch):
    dirs = build_tree(tmp_path)
    report(dirs, load_config(), tmp_path / "ledger")
    monkeypatch.setattr(
        V, "_lint", lambda task, select_all: {"exit": 0, "findings": []}
    )
    return dirs


def _run(tree, monkeypatch, fakes, **kw):
    monkeypatch.setattr(V, "_gate", fakes.module)
    return V.verify(tree, cfg=load_config(), adapter=object(), **kw)


def test_all_checks_pass_and_table_is_computed_from_the_gate_results(
    tree, monkeypatch, capsys
):
    f = Fakes()
    assert _run(tree, monkeypatch, f) == 0
    out = capsys.readouterr().out
    row = next(ln for ln in out.splitlines() if ln.startswith(REAL))
    assert "25/25" in row and "4/4" in row and "0.90" in row and "1.0 x3" in row
    assert sorted(f.cross_args) == [REAL, SYNTH]
    rec = json.loads((tree.evidence / "verify.json").read_text())
    assert rec["passed"] is True and set(rec["tasks"]) == {REAL, SYNTH}
    assert rec["tasks"][REAL]["checks"]["wrong"]["highest"] == 0.96


def test_a_hand_edit_after_packaging_fails_the_hash_check(tree, monkeypatch):
    task = tree.tasks / REAL
    (task / "instruction.md").write_text((task / "instruction.md").read_text() + "x\n")
    assert _run(tree, monkeypatch, Fakes()) == 1
    checks = {
        t: r["checks"]["hash"]
        for t, r in json.loads((tree.evidence / "verify.json").read_text())[
            "tasks"
        ].items()
    }
    assert checks[REAL]["passed"] is False and checks[REAL]["cell"] == "differs!"
    assert checks[SYNTH]["passed"] is True


def test_judged_equivalent_mutants_reach_the_mutation_gate(tree, monkeypatch):
    rec = tree.evidence / REAL / "mutation.json"
    data = json.loads(rec.read_text())
    rec.write_text(json.dumps({**data, "equivalent": ["m009"]}))
    f = Fakes()
    _run(tree, monkeypatch, f)
    assert {"m009"} in f.equivalent and set() in f.equivalent


def test_a_tamper_probe_that_scores_fails_the_run(tree, monkeypatch, capsys):
    """Negative control: the same tree, one gate failing, must exit 1."""
    assert _run(tree, monkeypatch, Fakes(tamper_reward=1.0)) == 1
    out = capsys.readouterr().out
    assert "0/4!" in out and "verify: FAIL" in out
    assert json.loads((tree.evidence / "verify.json").read_text())["passed"] is False


def test_a_lint_finding_fails_the_run(tree, monkeypatch):
    monkeypatch.setattr(
        V,
        "_lint",
        lambda task, select_all: (
            {"exit": 1, "findings": [{"rule": "x"}]}
            if select_all
            else {"exit": 0, "findings": []}
        ),
    )
    assert _run(tree, monkeypatch, Fakes()) == 1


def test_a_gate_that_raises_is_a_failed_check_not_a_crash(tree, monkeypatch, capsys):
    assert _run(tree, monkeypatch, Fakes(boom=True)) == 1
    rec = json.loads((tree.evidence / "verify.json").read_text())
    assert rec["tasks"][REAL]["checks"]["mutation"]["passed"] is False
    assert (
        rec["tasks"][REAL]["checks"]["tamper"]["passed"] is True
    )  # the others still ran


def test_a_wrong_patch_that_scores_one_is_not_caught(tree, monkeypatch, capsys):
    LOCAL["r10_custom_metavar"]["reward"], old = (
        1.0,
        LOCAL["r10_custom_metavar"]["reward"],
    )
    try:
        assert _run(tree, monkeypatch, Fakes()) == 1
    finally:
        LOCAL["r10_custom_metavar"]["reward"] = old
    assert "24/25!" in capsys.readouterr().out


def _declare_g8_failed(tree):
    for tid in (REAL, SYNTH):
        cert_file = tree.tasks / tid / "certificate.json"
        cert = json.loads(cert_file.read_text())
        gates = [g for g in cert["gates"] if g["gate"].split()[0] == "G8"]
        assert gates, "the certificate records G8"
        for g in gates:
            g["passed"] = False
        cert_file.write_text(json.dumps(cert, indent=1) + "\n")


def test_a_declared_breaker_survivor_passes_as_declared(tree, monkeypatch, capsys):
    """G8 is a Should gate: a survivor the certificate declares passes,
    marked, while the same survivor undeclared fails (the test above)."""
    _declare_g8_failed(tree)
    LOCAL["r10_custom_metavar"]["reward"], old = (
        1.0,
        LOCAL["r10_custom_metavar"]["reward"],
    )
    try:
        assert _run(tree, monkeypatch, Fakes()) == 0
    finally:
        LOCAL["r10_custom_metavar"]["reward"] = old
    assert "24/25 (declared)" in capsys.readouterr().out


class _AblationSurvivor(Fakes):
    def _ablation(self, adapter, ws, cand):
        rows = [{"name": "abl_drop_r1", "reward": 1.0, "applied": True}]
        ws.write_gate_details("ablation", {"patches": rows})
        return _g("G6 ablation", "strict", True)


def test_an_ablation_survivor_fails_even_with_g8_declared(tree, monkeypatch, capsys):
    """G6 is a Must gate: declaring G8 never excuses an ablation survivor."""
    _declare_g8_failed(tree)
    assert _run(tree, monkeypatch, _AblationSurvivor()) == 1
    assert "25/26!" in capsys.readouterr().out


class _NoWrongPatches(Fakes):
    def _ablation(self, adapter, ws, cand):
        ws.write_gate_details("ablation", {"patches": []})
        return _g("G6 ablation", "strict", True)

    def _breaker(self, adapter, ws, cand, min_patches):
        ws.write_gate_details("breaker", {"patches": []})
        return _g("G8 breaker", "strict", False)


def test_no_wrong_patches_fails_even_with_g8_declared(tree, monkeypatch, capsys):
    """An empty attack set is missing evidence, not a declared Should failure."""
    _declare_g8_failed(tree)
    assert _run(tree, monkeypatch, _NoWrongPatches()) == 1
    assert "0/0!" in capsys.readouterr().out


def test_missing_evidence_fails_instead_of_passing_vacuously(tree, monkeypatch):
    (tree.evidence / REAL / "candidate.json").unlink()
    assert _run(tree, monkeypatch, Fakes()) == 1


def test_no_tasks_is_not_a_pass(tmp_path, monkeypatch):
    from crucible.config import Dirs

    assert V.verify(Dirs(out=tmp_path), cfg=load_config(), adapter=object()) == 1


def test_view_holds_every_attack_the_report_recorded(tree, tmp_path):
    ws, cand = V.build_view(tree, REAL, tmp_path / "view")
    n = {
        k: len(list(ws.attacks(k).glob("*.patch")))
        for k in ("breaker", "ablation", "tamper", "solver")
    }
    assert n == {"breaker": 25, "ablation": 0, "tamper": 4, "solver": 1}
    assert cand.id == REAL and ws.load().id == REAL
    assert (ws.feature_dir / cand.feature_test_file).exists()
    assert (
        json.loads((ws.attacks("breaker") / "manifest.json").read_text())[
            "r01_not_exported"
        ]["violates"]
        == "R1"
    )
