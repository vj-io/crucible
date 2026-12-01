"""F2 code map of click at the baseline, read with ast."""

from __future__ import annotations

import json

from crucible.adapters import get_adapter
from crucible.adapters.click_codemap import build_code_map
from crucible.config import Dirs
from crucible.stages import codemap


def test_code_map_of_the_baseline(tmp_path):
    adapter = get_adapter("click")
    checkout = adapter.checkout(tmp_path / "repo")
    cmap = build_code_map(checkout, adapter.subsystems)
    types = cmap.modules["src/click/types.py"]
    assert {"ParamType", "Choice", "IntRange", "convert_type"} <= set(types)
    assert not [n for n in types if n.startswith("_")]
    assert "F" not in cmap.modules["src/click/core.py"]  # TypeVar, not API
    init = cmap.modules["src/click/__init__.py"]
    assert {"Option", "echo", "ParamType"} <= set(init)  # explicit re-exports
    assert "tests/test_types/test_Choice.py" in cmap.tests_for["src/click/types.py"]
    assert (
        "tests/test_shell_completion.py"
        in cmap.tests_for["src/click/shell_completion.py"]
    )
    assert "tests/test_testing.py" in cmap.tests_for["src/click/testing.py"]
    text = cmap.to_prompt("shell-completion")
    assert text.startswith("src/click/shell_completion.py:") and "types.py" not in text


def test_stage_caches_and_reloads(tmp_path):
    adapter = get_adapter("click")
    dirs = Dirs(out=tmp_path)
    built = codemap.build(adapter, dirs)
    assert json.loads((tmp_path / "work" / "codemap.json").read_text())["modules"]
    loaded = codemap.load_or_build(adapter, dirs)
    assert loaded == built
    s = codemap.summary(loaded)
    assert s["modules"] == len(built.modules) >= 15 and s["public_symbols"] > 150
