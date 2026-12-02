import pytest

from crucible.adapters import get_adapter
from crucible.config import load_config
from crucible.gates import scope

ADD_IMPORT = """diff --git a/src/click/types.py b/src/click/types.py
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -4,6 +4,7 @@ import abc
 import collections.abc as cabc
 import enum
 import os
+import requests
 import stat
 import sys
 import typing as t
"""


def _run(ws, cand):
    return scope.run(get_adapter("click"), cand, ws, load_config())


def test_example_passes(example_ws):
    ws, cand = example_ws
    g = _run(ws, cand)
    assert (
        g.passed
        and g.metrics["added_lines"] == 139
        and g.metrics["patch_size_warning"] is None
    )


def test_third_party_import_fails(example_ws):
    ws, cand = example_ws
    ws.solution.write_text(ADD_IMPORT)
    g = _run(ws, cand)
    assert not g.passed
    assert "third-party-import" in open(g.details_path).read()


@pytest.mark.parametrize(
    "line",
    ["import subprocess", "x = os.system('ls')", "token = api_key", "import socket"],
)
def test_forbidden_constructs_in_patch(example_ws, line):
    ws, cand = example_ws
    ws.solution.write_text(ADD_IMPORT.replace("import requests", line))
    assert not _run(ws, cand).passed


def test_forbidden_construct_in_tests(example_ws):
    ws, cand = example_ws
    f = ws.feature_dir / "test_bytesize_feature.py"
    f.write_text(f.read_text() + "\nimport subprocess\n")
    assert not _run(ws, cand).passed


def test_patch_outside_the_source_dirs_fails(example_ws):
    ws, cand = example_ws
    ws.solution.write_text(
        ADD_IMPORT.replace("src/click/types.py", "tests/test_x.py").replace(
            "import requests", "import abc"
        )
    )
    assert not _run(ws, cand).passed


def test_bad_change_kind_fails(example_ws):
    ws, cand = example_ws
    cand.change_kind = "bug-fix"
    assert not _run(ws, cand).passed


def test_size_outside_range_fails(example_ws):
    ws, cand = example_ws
    cfg = load_config().model_copy(deep=True)
    cfg.gates.patch_size["max_added_lines"] = 100
    g = scope.run(get_adapter("click"), cand, ws, cfg)
    assert not g.passed and g.metrics["patch_size_warning"] == "above max_added_lines"
    assert g.metrics["problems"] == 1
