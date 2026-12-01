"""Fixtures for the gate tests: the worked example's wrong patches as attack
directories, and a copy of its workspace with one requirement's tests deleted."""

from __future__ import annotations

import ast
import json
import shutil
from pathlib import Path

from crucible.config import ROOT
from crucible.workspace import Workspace

EVIDENCE = ROOT / "examples" / "evidence" / "click-bytesize-type"
WRONG = EVIDENCE / "wrong_patches"


def install_breaker(ws: Workspace) -> None:
    """All of the kit's wrong patches, origin `breaker`."""
    d = ws.attacks("breaker")
    d.mkdir(parents=True)
    manifest = json.loads((WRONG / "manifest.json").read_text())
    for p in WRONG.glob("*.patch"):
        shutil.copy(p, d)
    (d / "manifest.json").write_text(
        json.dumps({k: {**v, "origin": "breaker"} for k, v in manifest.items()})
    )


def install_ablation(ws: Workspace) -> None:
    """One wrong patch per requirement R1..R10, standing in for the ablator's."""
    d = ws.attacks("ablation")
    d.mkdir(parents=True)
    manifest = json.loads((WRONG / "manifest.json").read_text())
    chosen: dict[str, str] = {}
    for name, meta in sorted(manifest.items()):
        if name.startswith("r"):
            chosen.setdefault(meta["violates"], name)
    for name in chosen.values():
        shutil.copy(WRONG / f"{name}.patch", d)
    (d / "manifest.json").write_text(
        json.dumps({n: {**manifest[n], "origin": "ablation"} for n in chosen.values()})
    )


def drop_tests(ws: Workspace, requirement: str) -> list[str]:
    """Delete the `test_r<N>_*` functions from the feature tests (feature dir and
    the assembled verifier dir) and from fail_to_pass.json; return the ids removed."""
    prefix = f"test_{requirement.lower()}_"
    for path in (
        ws.feature_dir / "test_bytesize_feature.py",
        ws.tests / "test_bytesize_feature.py",
    ):
        text = path.read_text()
        lines = text.splitlines(keepends=True)
        doomed = [
            n
            for n in ast.parse(text).body
            if isinstance(n, ast.FunctionDef) and n.name.startswith(prefix)
        ]
        for n in sorted(doomed, key=lambda n: -n.lineno):
            first = min([n.lineno, *(d.lineno for d in n.decorator_list)])
            del lines[first - 1 : n.end_lineno]
        path.write_text("".join(lines))
    f2p = ws.tests / "fail_to_pass.json"
    ids = json.loads(f2p.read_text())
    removed = [i for i in ids if f"::{prefix}" in i]
    f2p.write_text(json.dumps([i for i in ids if i not in removed]))
    return removed


def copy_ws(ws: Workspace, dest: Path) -> Workspace:
    shutil.copytree(ws.root, dest)
    return Workspace(dest)


def synthetic_ws(adapter, root: Path, dirname: str, func: str) -> Workspace:
    """A tiny task whose feature is `click.<func>() == 1`, reusing the example's
    verifier files. Its solution adds `func` to the package source."""
    import subprocess
    import tempfile

    from conftest import EXAMPLE, EXAMPLE_NONCE

    from crucible.models import Candidate, Slot

    ws = Workspace(root / dirname)
    shutil.copytree(EXAMPLE / "tests", ws.tests)
    (ws.tests / "Dockerfile").unlink()
    (ws.tests / "test_bytesize_feature.py").unlink()
    test = f"import click\n\n\ndef test_r1_{func}():\n    assert click.{func}() == 1\n"
    (ws.tests / f"test_{func}_feature.py").write_text(test)
    f2p = [f"tests.test_{func}_feature::test_r1_{func}"]
    (ws.tests / "fail_to_pass.json").write_text(json.dumps(f2p))
    ws.feature_dir.mkdir(parents=True)
    (ws.feature_dir / f"test_{func}_feature.py").write_text(test)
    ws.instruction.write_text(f"Add `click.{func}()`, which returns 1.\n")
    with tempfile.TemporaryDirectory() as tmp:
        repo = adapter.git_checkout(Path(tmp) / "r")
        init = repo / adapter.package_init
        init.write_text(init.read_text() + f"\n\ndef {func}() -> int:\n    return 1\n")
        ws.solution.write_text(
            subprocess.run(
                ["git", "diff"], cwd=repo, capture_output=True, text=True
            ).stdout
        )
    cand = Candidate(
        id=dirname,
        slot=Slot(
            id="s",
            subsystem="param-types",
            change_kind="new-public-api",
            depth="isolated",
            size="small",
        ),
        change_kind="new-public-api",
        feature_test_file=f"test_{func}_feature.py",
        canary_nonce=EXAMPLE_NONCE,
        fail_to_pass=f2p,
    )
    ws.save(cand)
    return ws
