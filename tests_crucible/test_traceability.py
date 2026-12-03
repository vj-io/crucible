from crucible.adapters.python_lang import package_names
from crucible.gates import traceability


def test_example_passes(example_ws):
    ws, cand = example_ws
    g = traceability.run(cand, ws)
    assert g.passed, g.metrics
    assert g.metrics["requirements"] == 10 and g.metrics["tests"] == 25


def test_untagged_test_fails(example_ws):
    ws, cand = example_ws
    f = ws.feature_dir / "test_bytesize_feature.py"
    f.write_text(f.read_text() + "\n\ndef test_extra_untagged():\n    assert True\n")
    g = traceability.run(cand, ws)
    assert not g.passed and g.metrics["untagged"] == 1


def test_test_for_an_unknown_requirement_fails(example_ws):
    ws, cand = example_ws
    f = ws.feature_dir / "test_bytesize_feature.py"
    f.write_text(f.read_text() + "\n\ndef test_r99_nothing():\n    assert True\n")
    assert not traceability.run(cand, ws).passed


def test_requirement_without_a_test_fails(example_ws):
    ws, cand = example_ws
    f = ws.feature_dir / "test_bytesize_feature.py"
    f.write_text(
        f.read_text()
        .replace("def test_r9_repr", "def test_r1_repr_again")
        .replace("def test_r9_info_dict", "def test_r1_info_dict")
    )
    g = traceability.run(cand, ws)
    assert not g.passed and g.metrics["uncovered"] == 1


def test_new_public_name_missing_from_the_instruction_fails(example_ws):
    ws, cand = example_ws
    ws.instruction.write_text(
        ws.instruction.read_text().replace("ByteSize", "the type")
    )
    g = traceability.run(cand, ws)
    assert not g.passed and g.metrics["unmentioned_names"] >= 1


def test_name_found_through_a_submodule_or_alias():
    names = package_names(
        "import click as c\nfrom click.types import Frob\nc.Zed()\nc.testing.CliRunner()\n",
        "click",
        {"testing"},
    )
    assert names == {"Frob", "Zed", "CliRunner"}
