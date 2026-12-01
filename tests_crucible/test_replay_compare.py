import json
import shutil

from crucible.config import ROOT
from crucible.stages.replay_compare import local_package_hash, replay_compare

EXAMPLE = ROOT / "examples" / "tasks" / "click-bytesize-type"


def _tree(root):
    shutil.copytree(EXAMPLE, root / "tasks" / EXAMPLE.name)
    (root / "tasks" / EXAMPLE.name / "certificate.json").write_text("{}")
    return root / "tasks"


def test_identical_copies_return_zero(tmp_path, capsys):
    a = _tree(tmp_path / "a")
    shutil.copytree(a, tmp_path / "b" / "tasks")
    ev = tmp_path / "ev"
    assert replay_compare(a, tmp_path / "b" / "tasks", ev) == 0
    rec = json.loads((ev / "replay.json").read_text())
    assert rec["identical"] and rec["tasks"][0]["status"] == "match"
    assert "identical" in capsys.readouterr().out


def test_one_byte_in_a_task_file_fails(tmp_path):
    a = _tree(tmp_path / "a")
    b = tmp_path / "b" / "tasks"
    shutil.copytree(a, b)
    f = b / EXAMPLE.name / "instruction.md"
    f.write_bytes(f.read_bytes() + b" ")
    ev = tmp_path / "ev"
    assert replay_compare(a, b, ev) == 1
    assert (
        json.loads((ev / "replay.json").read_text())["tasks"][0]["status"] == "differ"
    )


def test_certificate_change_is_ignored(tmp_path):
    a = _tree(tmp_path / "a")
    b = tmp_path / "b" / "tasks"
    shutil.copytree(a, b)
    (b / EXAMPLE.name / "certificate.json").write_text('{"x": 1}')
    assert replay_compare(a, b, tmp_path / "ev") == 0


def test_different_task_ids_fail(tmp_path):
    a = _tree(tmp_path / "a")
    b = tmp_path / "b" / "tasks"
    shutil.copytree(a, b)
    shutil.move(b / EXAMPLE.name, b / "other-task")
    assert replay_compare(a, b, tmp_path / "ev") == 1


def test_empty_trees_do_not_count_as_identical(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    assert replay_compare(tmp_path / "a", tmp_path / "b", tmp_path / "ev") == 1


def test_hash_depends_on_paths_not_only_bytes(tmp_path):
    d1, d2 = tmp_path / "1", tmp_path / "2"
    (d1).mkdir()
    (d2).mkdir()
    (d1 / "a").write_text("x")
    (d2 / "b").write_text("x")
    assert local_package_hash(d1) != local_package_hash(d2)
