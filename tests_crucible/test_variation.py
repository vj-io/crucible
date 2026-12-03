"""Variation gate on synthetic tasks: no Docker, only patches and instructions."""

import json

from crucible.adapters import get_adapter
from crucible.adapters.python_lang import changed_symbols
from crucible.config import Dirs, load_config
from crucible.gates import variation
from crucible.models import Candidate, Requirement, Slot
from crucible.workspace import Workspace

CLICK = get_adapter("click")


def _patch(path: str, symbol: str) -> str:
    return (
        f"--- a/src/pkg/{path}\n+++ b/src/pkg/{path}\n@@ -10,3 +10,6 @@\n x = 1\n"
        f"+\n+class {symbol}:\n+    value = 1\n y = 2\n"
    )


def _task(tmp_path, tid, subsystem, kind, depth, n_req, path, symbol, text):
    ws = Workspace(tmp_path / tid)
    ws.setter.mkdir(parents=True)
    ws.solution.write_text(_patch(path, symbol))
    ws.instruction.write_text(text)
    cand = Candidate(
        id=tid,
        slot=Slot(
            id=tid, subsystem=subsystem, change_kind=kind, depth=depth, size="small"
        ),
        change_kind=kind,
        requirements=[
            Requirement(id=f"R{i}", name="n", text="t") for i in range(1, n_req + 1)
        ],
    )
    ws.save(cand)
    return ws, cand


def _set(tmp_path, specs):
    made = [_task(tmp_path, *s) for s in specs]
    return [c for _, c in made], [w for w, _ in made]


GOOD = [
    (
        "a",
        "param-types",
        "new-public-api",
        "isolated",
        5,
        "types.py",
        "Alpha",
        "Parse sizes into integers with units.",
    ),
    (
        "b",
        "help-formatting",
        "extension",
        "paired",
        8,
        "formatting.py",
        "Beta",
        "Group help output under headings.",
    ),
    (
        "c",
        "terminal-io",
        "behaviour-change",
        "cross-cutting",
        11,
        "termui.py",
        "Gamma",
        "Echo tables aligned to terminal width.",
    ),
]


def test_good_set_passes_and_writes_json(tmp_path):
    cands, wss = _set(tmp_path, GOOD)
    g = variation.run(CLICK, cands, wss, load_config(), Dirs(out=tmp_path / "out"))
    assert g.passed, g.metrics
    data = json.loads(
        (tmp_path / "out" / "evidence" / "set" / "variation.json").read_text()
    )
    assert len(data["pairs"]) == 3 and data["max"]["symbols"] == 0.0
    assert all(c["passed"] for c in data["constraints"].values())
    assert data["slot_coverage"]["change_kinds"] == [
        "behaviour-change",
        "extension",
        "new-public-api",
    ]


def test_each_constraint_can_fail(tmp_path):
    cfg = load_config()
    cases = {
        "distinct_subsystems": lambda s: s[1].__setitem__(1, "param-types"),
        "all_change_kinds": lambda s: s[2].__setitem__(2, "extension"),
        "interacting_tasks": lambda s: (
            s[1].__setitem__(3, "isolated"),
            s[2].__setitem__(3, "isolated"),
        ),
        "no_shared_symbol": lambda s: (
            s[1].__setitem__(5, "types.py"),
            s[1].__setitem__(6, "Alpha"),
        ),
        "requirement_counts": lambda s: s[2].__setitem__(4, 7),
    }
    for name, tweak in cases.items():
        specs = [list(s) for s in GOOD]
        tweak(specs)
        d = tmp_path / name
        d.mkdir()
        cands, wss = _set(d, [tuple(s) for s in specs])
        g = variation.run(CLICK, cands, wss, cfg, Dirs(out=d / "out"))
        assert not g.passed, name
        assert g.metrics[f"constraint_{name}"] is False
        assert (
            sum(v is False for k, v in g.metrics.items() if k.startswith("constraint_"))
            == 1
        ), name


def test_overlap_metrics(tmp_path):
    same = (
        "x",
        "param-types",
        "extension",
        "isolated",
        5,
        "types.py",
        "Alpha",
        "Parse sizes into integers with units.",
    )
    cands, wss = _set(tmp_path, [GOOD[0], ("a2", *same[1:])])
    g = variation.run(CLICK, cands, wss, load_config(), Dirs(out=tmp_path / "out"))
    assert g.metrics["max_file_jaccard"] == 1.0
    assert g.metrics["max_symbol_jaccard"] == 1.0
    assert g.metrics["max_instruction_jaccard"] == 1.0


def test_changed_symbols_reads_hunk_context_and_ignores_imports():
    patch = (
        "--- a/src/pkg/core.py\n+++ b/src/pkg/core.py\n@@ -5,3 +5,4 @@ class Context:\n"
        "     def a(self):\n+        return 2\n     pass\n"
        "--- a/src/pkg/__init__.py\n+++ b/src/pkg/__init__.py\n@@ -1,1 +1,2 @@\n"
        " from .x import y\n+from .types import Z as Z\n"
    )
    assert changed_symbols(patch) == {"src/pkg/core.py::Context"}
