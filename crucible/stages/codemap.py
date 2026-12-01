"""F2: the code map of the baseline, built once through the adapter and
cached at work/codemap.json."""

from __future__ import annotations

import json
import tempfile
from dataclasses import asdict
from pathlib import Path

from crucible.adapters.base import CodeMap, Subsystem
from crucible.config import Dirs


def build(adapter, dirs: Dirs) -> CodeMap:
    """Code map of a fresh baseline checkout; written to work/codemap.json."""
    with tempfile.TemporaryDirectory(prefix="crucible-codemap-") as tmp:
        cmap = adapter.code_map(adapter.checkout(Path(tmp) / "repo"))
    dirs.work.mkdir(parents=True, exist_ok=True)
    (dirs.work / "codemap.json").write_text(json.dumps(asdict(cmap), indent=1) + "\n")
    return cmap


def load_or_build(adapter, dirs: Dirs) -> CodeMap:
    path = dirs.work / "codemap.json"
    if not path.exists():
        return build(adapter, dirs)
    raw = json.loads(path.read_text())
    return CodeMap(
        modules=raw["modules"],
        tests_for=raw["tests_for"],
        subsystems=[Subsystem(**s) for s in raw["subsystems"]],
    )


def summary(cmap: CodeMap) -> dict:
    """Counts for the CLI and the acceptance log."""
    return {
        "modules": len(cmap.modules),
        "public_symbols": sum(len(v) for v in cmap.modules.values()),
        "modules_with_tests": len(cmap.tests_for),
        "per_module": {m: len(s) for m, s in sorted(cmap.modules.items())},
    }
