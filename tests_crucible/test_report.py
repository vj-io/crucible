"""report(): evidence, certificates, funnel, ledger index, dashboard.

The tree is built from the worked example's real evidence (its 33 scenario
rows and patches). What the example does not have (mutation, judge, Harbor
x3, a second task, a rejection, ledger records) is synthetic and says so.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from conftest import EXAMPLE, EXAMPLE_EVIDENCE, build_example_ws

from crucible.config import Dirs, load_config
from crucible.models import Candidate, Certificate, GateResult, Slot
from crucible.stages.replay_compare import local_package_hash
from crucible.stages.report import report

REAL = "click-bytesize-type"
SYNTH = "click-synthetic-demo"
REJECTED = "click-synthetic-rejected"


def _gate(code, name, group, passed=True, **metrics):
    return GateResult(
        gate=f"{code} {name}",
        group=group,
        priority="must",
        passed=passed,
        metrics=metrics,
    )


def _make_candidate(root: Path, cid: str, synthetic: bool) -> Candidate:
    ws, cand = build_example_ws(root / "work" / cid)
    cand.id = cid
    if synthetic:
        cand.title = "SYNTHETIC: " + cand.title
        cand.slot = Slot(
            id="s01",
            subsystem="help-formatting",
            change_kind="extension",
            depth="paired",
            size="medium",
        )
    cand.ledger_keys = [f"key-{cid}-setter", f"key-{cid}-breaker"]
    cand.pass_to_pass_count = 2434
    cand.gates = [
        _gate("G1", "fail-to-pass", "sound", f2p=25),
        _gate("G4", "oracle", "solvable", reward=1.0),
        _gate("G7", "mutation", "strict", score=0.925, synthetic=synthetic),
        _gate("G8", "breaker", "strict", patches=25),
        _gate("G9", "tamper", "strict", blocked=4),
    ]
    ws.save(cand)
    local = json.loads((EXAMPLE_EVIDENCE / "local_gate.json").read_text())
    ws.write_gate_details("pregate", local["results"])
    ws.write_gate_details(
        "mutation",
        {
            "total": 40,
            "killed": 37,
            "survivors": [{"name": "m017", "reward": 1.0, "description": "synthetic"}],
        },
    )
    for kind, src in (("breaker", "wrong_patches"), ("tamper", "tamper_probes")):
        shutil.copytree(EXAMPLE_EVIDENCE / src, ws.attacks(kind))
    solver = ws.attacks("solver")
    solver.mkdir(parents=True)
    ref = ws.solution.read_text()
    (solver / "s1.patch").write_text(ref + "\n# differs\n")
    (solver / "meta.json").write_text(json.dumps({"s1": {"model": "synthetic-solver"}}))
    ws.write_gate_details(
        "second_solution", [{"scenario": "solver:s1", "reward": 1.0, "f2p_failed": []}]
    )
    ws.judge_file.write_text(json.dumps({"scores": {"clarity": 5, "scope": 4}}))
    return cand


def build_tree(root: Path) -> Dirs:
    """Real task + a synthetic second task + a synthetic rejection."""
    dirs = Dirs(out=root)
    for cid, synthetic in ((REAL, False), (SYNTH, True)):
        _make_candidate(root, cid, synthetic)
        shutil.copytree(EXAMPLE, dirs.tasks / cid)
        run = {"reward": 0.0, "regression_ok": True}
        (dirs.evidence / cid / "harbor").mkdir(parents=True)
        (dirs.evidence / cid / "harbor" / "summary.json").write_text(
            json.dumps(
                {
                    "lint": {
                        "default": {"exit": 0, "findings": []},
                        "all": {"exit": 0, "findings": []},
                    },
                    "nop": [run] * 3,
                    "oracle": [{"reward": 1.0}] * 3,
                }
            )
        )
    (dirs.work / "plan.json").write_text(
        json.dumps([{"id": "s00"}, {"id": "s01"}, {"id": "s02"}])
    )
    (dirs.rejected / REJECTED).mkdir(parents=True)
    (dirs.rejected / REJECTED / "reason.json").write_text(
        json.dumps(
            {"gate": "G7 mutation", "reason": "synthetic: score 0.60 below 0.85"}
        )
    )
    (dirs.evidence / "set").mkdir(parents=True)
    (dirs.evidence / "set" / "cross_task.json").write_text(
        json.dumps(
            {
                "tasks": [REAL, SYNTH],
                "violations": [],
                "errors": [],
                "matrix": {
                    REAL: {SYNTH: {"f2p_passed": 0, "f2p_total": 25, "reward": 0.0}},
                    SYNTH: {REAL: {"f2p_passed": 0, "f2p_total": 25, "reward": 0.0}},
                },
            }
        )
    )
    (dirs.evidence / "set" / "variation.json").write_text(
        json.dumps(
            {
                "max": {"instruction": 0.31},
                "pairs": [
                    {
                        "a": REAL,
                        "b": SYNTH,
                        "files": 0.0,
                        "symbols": 0.0,
                        "instruction": 0.31,
                    }
                ],
                "constraints": {
                    "distinct_subsystems": {"passed": True, "detail": "synthetic"}
                },
            }
        )
    )
    ledger = root / "ledger"
    ledger.mkdir()
    for key, agent, cost in (
        (f"key-{REAL}-setter", "setter", 0.5),
        (f"key-{REAL}-breaker", "breaker", 0.25),
        (f"key-{SYNTH}-setter", "setter", 0.25),
        ("key-rej", "setter", 1.0),
    ):
        (ledger / f"{key}.json").write_text(
            json.dumps(
                {
                    "key": key,
                    "agent": agent,
                    "model": "synthetic-model",
                    "usage": {
                        "input_tokens": 100,
                        "output_tokens": 10,
                        "cost_usd": cost,
                    },
                    "seconds": 10.0,
                }
            )
        )
    # the rejected candidate's call is attributed through its own record
    rec = json.loads((ledger / "key-rej.json").read_text())
    rec["candidate"] = REJECTED
    (ledger / "key-rej.json").write_text(json.dumps(rec))
    return dirs


def _cfg():
    return load_config()


def test_report_writes_every_evidence_file_and_valid_certificates(tmp_path):
    dirs = build_tree(tmp_path)
    before = {t: local_package_hash(dirs.tasks / t) for t in (REAL, SYNTH)}
    files_before = {
        p.relative_to(dirs.tasks) for p in dirs.tasks.rglob("*") if p.is_file()
    }
    summary = report(dirs, _cfg(), tmp_path / "ledger")

    for cid in (REAL, SYNTH):
        ev = dirs.evidence / cid
        for rel in (
            "pregate.json",
            "mutation.json",
            "judge.json",
            "candidate.json",
            "wrong_patches/manifest.json",
            "tamper_probes/manifest.json",
            "second_solutions/manifest.json",
            "harbor/summary.json",
        ):
            assert (ev / rel).is_file(), rel
        cert = Certificate.model_validate_json(
            (dirs.tasks / cid / "certificate.json").read_text()
        )
        assert cert.provenance["human_edits"] == []
        assert cert.package_sha256 == before[cid]
        assert cert.harbor["as_expected"] is True
    for rel in ("set/funnel.json", "ledger_index.json", "summary.json"):
        assert (dirs.evidence / rel).is_file(), rel
    assert (dirs.report / "index.html").stat().st_size > 1000
    # only certificate.json is added to a package; the package hash is unchanged
    files_after = {
        p.relative_to(dirs.tasks) for p in dirs.tasks.rglob("*") if p.is_file()
    }
    assert files_after - files_before == {
        Path(REAL) / "certificate.json",
        Path(SYNTH) / "certificate.json",
    }
    assert {t: local_package_hash(dirs.tasks / t) for t in (REAL, SYNTH)} == before
    assert summary["tasks_shipped"]["value"] == 2


def test_headline_numbers_match_the_examples_own_gate_output(tmp_path):
    dirs = build_tree(tmp_path)
    s = report(dirs, _cfg(), tmp_path / "ledger")
    real = json.loads((EXAMPLE_EVIDENCE / "local_gate.json").read_text())
    # 25 wrong patches per task, tamper 4 of 4: counted from the example's own files
    assert s["wrong_patches_tried"]["value"] == 2 * 25
    assert s["highest_wrong_patch_reward"]["value"] == real["max_wrong_patch_reward"]
    assert s["tamper_probes_blocked"]["value"] == [8, 8]
    assert s["second_solutions_at_1_0"]["value"] == 2
    assert s["harbor_as_expected"]["value"] == [2, 2]
    assert s["mutation_score_range"]["value"] == [0.925, 0.925]
    assert s["agent_solve_rate"]["display"] == "not measured"
    cert = json.loads((dirs.tasks / REAL / "certificate.json").read_text())
    tagged = [w for w in cert["wrong_patches"] if w["violates"]]
    assert len(tagged) == 25 and all(w["caught_by"] for w in tagged)
    assert (
        next(t for t in cert["tamper_probes"] if t["name"].startswith("t1"))["reward"]
        == 0.0
    )
    assert cert["second_solutions"][0]["differs"] is True


def test_funnel_counts_and_rejection_reason(tmp_path):
    dirs = build_tree(tmp_path)
    report(dirs, _cfg(), tmp_path / "ledger")
    f = json.loads((dirs.evidence / "set" / "funnel.json").read_text())
    assert (f["planned"], f["shipped"], f["rejected"], f["unfinished"]) == (3, 2, 1, 0)
    st = {s["code"]: s for s in f["stations"]}
    assert st["G7"]["arrived"] == 3 and st["G7"]["rejected"][0]["id"] == REJECTED
    assert st["G8"]["arrived"] == 2
    assert f["rejected_per_gate"]["G7 mutation"][0]["reason"].startswith("synthetic")


def test_ledger_index_prices_rejected_candidates_into_the_shipped_tasks(tmp_path):
    dirs = build_tree(tmp_path)
    report(dirs, _cfg(), tmp_path / "ledger")
    idx = json.loads((dirs.evidence / "ledger_index.json").read_text())
    assert idx["totals"]["cost_usd"] == 2.0
    assert idx["per_shipped_task"][REAL]["cost_usd"] == 0.75
    assert idx["rejected_candidates"]["cost_usd"] == 1.0
    assert idx["all_in_per_shipped_task"]["cost_usd"] == 1.0
    assert idx["per_agent"]["setter"]["calls"] == 3


def test_list_price_comes_from_the_cost_file_of_this_repository(tmp_path):
    dirs = build_tree(tmp_path)
    line = {
        "usd_per_shipped_task": 12.345,
        "forge_usd": 24.69,
        "calibration_usd": 0,
        "agent_runs": 2,
        "by_agent": {"setter": {"agent_runs": 2, "usd": 24.69}},
    }
    f = dirs.evidence / "cost" / "cost.json"
    f.parent.mkdir(parents=True)
    data = {"what": "w", "prices": {"source": "s", "read_on": "d"}}
    f.write_text(json.dumps({**data, "lines": {"other": line}}))
    s = report(dirs, _cfg(), tmp_path / "ledger")
    assert s["list_cost_usd_per_shipped_task"]["display"] == "not measured"
    f.write_text(json.dumps({**data, "lines": {_cfg().repo: line}}))
    s = report(dirs, _cfg(), tmp_path / "ledger")
    assert s["list_cost_usd_per_shipped_task"]["display"] == "$12.35"
    assert s["cost_usd_per_shipped_task"]["value"] == 1.0  # the ledger's own


def test_missing_inputs_are_not_measured_not_guessed(tmp_path):
    dirs = build_tree(tmp_path)
    shutil.rmtree(tmp_path / "ledger")
    (dirs.work / REAL / "gates" / "mutation.json").unlink()
    (dirs.work / REAL / "candidate.json").write_text(
        (dirs.work / SYNTH / "candidate.json").read_text().replace(SYNTH, REAL)
    )
    cand = Candidate.model_validate_json(
        (dirs.work / REAL / "candidate.json").read_text()
    )
    cand.gates = [g for g in cand.gates if not g.gate.startswith("G7")]
    (dirs.work / REAL / "candidate.json").write_text(cand.model_dump_json())
    s = report(dirs, _cfg(), tmp_path / "ledger")
    assert json.loads((dirs.evidence / REAL / "mutation.json").read_text()) == {
        "measured": False
    }
    assert s["cost_usd_per_shipped_task"]["display"] == "not measured"
    assert s["mutation_score_range"]["value"] == [0.925, 0.925]  # only the other task


def test_a_surviving_wrong_patch_shows_in_the_headline(tmp_path):
    """Negative control: a wrong patch that scores 1.0 must move the number."""
    dirs = build_tree(tmp_path)
    f = dirs.work / REAL / "gates" / "pregate.json"
    rows = json.loads(f.read_text())
    for r in rows:
        if r["scenario"] == "wrong:r10_custom_metavar":
            r["reward"], r["f2p_failed"] = 1.0, []
    f.write_text(json.dumps(rows))
    s = report(dirs, _cfg(), tmp_path / "ledger")
    assert s["highest_wrong_patch_reward"]["value"] == 1.0
    assert s["wrong_patches_at_1_0"]["display"] == "1 of 50"
    man = json.loads(
        (dirs.evidence / REAL / "wrong_patches" / "manifest.json").read_text()
    )
    entry = man["r10_custom_metavar.patch"]
    assert entry["reward"] == 1.0 and entry["caught_by_tagged"] is False


def test_added_headline_rows_come_from_verify_replay_and_ledger(tmp_path):
    dirs = build_tree(tmp_path)
    s = report(dirs, _cfg(), tmp_path / "ledger")
    # No verify.json or replay.json yet: unmeasured, not guessed.
    assert s["tamper_probes_blocked_verify"]["display"] == "not measured"
    assert s["replay_identical"]["display"] == "not measured"
    assert s["wrong_patches_at_1_0"]["display"] == "0 of 50"
    seconds = s["model_call_seconds_per_shipped_task"]["value"]
    assert s["model_call_hours_per_shipped_task"]["display"] == (
        f"{seconds / 3600:.1f} h"
    )

    def tamper(blocked, probes):
        return {
            "checks": {"tamper": {"metrics": {"probes": probes, "blocked": blocked}}}
        }

    (dirs.evidence / "verify.json").write_text(
        json.dumps({"tasks": {REAL: tamper(9, 9), SYNTH: tamper(8, 9)}})
    )
    (dirs.evidence / "replay.json").write_text(
        json.dumps(
            {
                "tasks": [
                    {"task": REAL, "status": "match"},
                    {"task": SYNTH, "status": "differ"},
                ]
            }
        )
    )
    s2 = report(dirs, _cfg(), tmp_path / "ledger")
    assert s2["tamper_probes_blocked_verify"]["value"] == [17, 18]
    assert s2["tamper_probes_blocked_verify"]["display"] == "17 of 18 (9 per task)"
    assert s2["replay_identical"]["display"] == "1 of 2 packages"
    # The new evidence moves only the rows that read it.
    moved = {"tamper_probes_blocked_verify", "replay_identical"}
    assert {k: v for k, v in s2.items() if k not in moved} == {
        k: v for k, v in s.items() if k not in moved
    }


def test_dashboard_embeds_data_and_makes_no_network_reference(tmp_path):
    dirs = build_tree(tmp_path)
    report(dirs, _cfg(), tmp_path / "ledger")
    html = (dirs.report / "index.html").read_text()
    assert "http://" not in html.replace("http://www.w3.org/2000/svg", "")
    assert "<link" not in html and 'src="http' not in html and "@import" not in html
    assert REAL in html and "highest_wrong_patch_reward" in html
    assert hashlib.sha256(html.encode()).hexdigest()


def test_equivalent_ruling_reason_comes_from_the_judge_call(tmp_path):
    from crucible.stages.report import _equivalent_reasons

    verdict = {
        "mutants": [
            {"id": "m1", "verdict": "equivalent", "test_needed": "None needed: falsy"},
            {"id": "m2", "verdict": "gap", "test_needed": "a test of x"},
        ]
    }
    (tmp_path / "k1.json").write_text(
        json.dumps({"agent": "judge", "output": {"text": json.dumps(verdict)}})
    )
    (tmp_path / "k2.json").write_text(
        json.dumps({"agent": "repair", "output": {"text": json.dumps(verdict)}})
    )
    cand = Candidate(
        id="c",
        slot=Slot(
            id="s",
            subsystem="x",
            change_kind="extension",
            depth="isolated",
            size="small",
        ),
        ledger_keys=["k1", "k2", "missing"],
    )
    assert _equivalent_reasons(tmp_path, cand) == {"m1": "None needed: falsy"}
