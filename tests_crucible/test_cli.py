"""`python -m crucible`: wiring of the subcommands."""

from __future__ import annotations

import json
import subprocess
import sys

from crucible import cli
from crucible.config import ROOT


def test_plan_writes_eight_slots_and_prints_the_check(tmp_path, capsys):
    assert (
        cli.main(["plan", "--repo", "click", "--count", "8", "--out", str(tmp_path)])
        == 0
    )
    out = capsys.readouterr().out
    raw = json.loads((tmp_path / "work" / "plan.json").read_text())
    assert len(raw["slots"]) == 8 and raw["plan_check"]["passed"] is True
    assert out.count("\ns0") == 7 and '"passed": true' in out


def test_default_plan_count_comes_from_config(tmp_path):
    assert cli.main(["plan", "--out", str(tmp_path)]) == 0
    assert len(json.loads((tmp_path / "work" / "plan.json").read_text())["slots"]) == 8


def test_codemap_prints_counts(tmp_path, capsys):
    assert cli.main(["codemap", "--out", str(tmp_path)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["modules"] >= 15 and summary["public_symbols"] > 150


def test_unbuilt_commands_exit_2(capsys):
    for cmd in ("calibrate", "audit"):
        assert cli.main([cmd]) == 2
        assert "not built yet" in capsys.readouterr().out


def test_forge_without_a_plan_says_so(tmp_path, capsys):
    assert cli.main(["forge", "--out", str(tmp_path)]) == 1
    assert "run `crucible plan` first" in capsys.readouterr().out


def test_forge_unknown_candidate(tmp_path, capsys):
    cli.main(["plan", "--out", str(tmp_path)])
    capsys.readouterr()
    assert cli.main(["forge", "--candidate", "click-nope", "--out", str(tmp_path)]) == 1
    assert "no slot or candidate for some of ['click-nope']" in capsys.readouterr().out


def test_report_compare(tmp_path, capsys):
    for side in ("a", "b"):
        t = tmp_path / side / "click-x"
        t.mkdir(parents=True)
        (t / "task.toml").write_text("x = 1\n")
    assert (
        cli.main(["report", "--compare", str(tmp_path / "a"), str(tmp_path / "b")]) == 0
    )
    (tmp_path / "b" / "click-x" / "task.toml").write_text("x = 2\n")
    assert (
        cli.main(["report", "--compare", str(tmp_path / "a"), str(tmp_path / "b")]) == 1
    )


def test_module_entry_point():
    r = subprocess.run(
        [sys.executable, "-m", "crucible", "calibrate"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 2 and "not built yet" in r.stdout
