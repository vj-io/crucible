"""Shared fixtures for Crucible's own tests.

`example_ws` turns the starter kit's hand-built worked example
(examples/tasks/click-bytesize-type) into a candidate workspace, so every
gate can be tested against a task whose correct results are known
(examples/evidence/click-bytesize-type/local_gate.txt).
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from crucible.config import ROOT
from crucible.models import Candidate, Requirement, Slot
from crucible.workspace import Workspace

EXAMPLE = ROOT / "examples" / "tasks" / "click-bytesize-type"
EXAMPLE_EVIDENCE = ROOT / "examples" / "evidence" / "click-bytesize-type"
EXAMPLE_NONCE = "7f3a9c"


def pytest_configure(config):
    config.addinivalue_line("markers", "docker: needs a running Docker daemon")


def example_requirements() -> list[Requirement]:
    text = (EXAMPLE / "instruction.md").read_text()
    reqs = []
    for m in re.finditer(
        r"^\*\*(R\d+)\. ([^*]+?)\.\*\*(.*?)(?=^\*\*R\d+\.|^## )", text, re.M | re.S
    ):
        reqs.append(
            Requirement(id=m.group(1), name=m.group(2).strip(), text=m.group(3).strip())
        )
    return reqs


def build_example_ws(root: Path) -> tuple[Workspace, Candidate]:
    ws = Workspace(root)
    ws.feature_dir.mkdir(parents=True)
    shutil.copy(EXAMPLE / "instruction.md", ws.instruction)
    shutil.copy(EXAMPLE / "solution" / "solution.patch", ws.solution)
    shutil.copy(EXAMPLE / "tests" / "test_bytesize_feature.py", ws.feature_dir)
    reqs = example_requirements()
    ws.requirements_file.write_text(
        json.dumps([r.model_dump() for r in reqs], indent=1)
    )
    meta = {
        "title": "Add a ByteSize parameter type",
        "slug": "bytesize-type",
        "summary": "Add a click.ByteSize parameter type that parses human-readable sizes into exact integer byte counts.",
        "category": "param-types",
        "change_kind": "new-public-api",
        "changed_symbols": ["ByteSize"],
        "novelty_probes": ["ByteSize"],
        "expected_changes": [],
    }
    ws.meta_file.write_text(json.dumps(meta, indent=1))
    # The example ships complete lists; copy its verifier dir as-is.
    shutil.copytree(EXAMPLE / "tests", ws.tests)
    (ws.tests / "Dockerfile").unlink()
    cand = Candidate(
        id="click-bytesize-type",
        slot=Slot(
            id="s00",
            subsystem="param-types",
            change_kind="new-public-api",
            depth="isolated",
            size="large",
            idea="ByteSize",
        ),
        title=meta["title"],
        summary=meta["summary"],
        category=meta["category"],
        change_kind="new-public-api",
        requirements=reqs,
        changed_symbols=meta["changed_symbols"],
        novelty_probes=meta["novelty_probes"],
        feature_test_file="test_bytesize_feature.py",
        canary_nonce=EXAMPLE_NONCE,
        fail_to_pass=json.loads((EXAMPLE / "tests" / "fail_to_pass.json").read_text()),
        canary=json.loads((EXAMPLE / "tests" / "canary.json").read_text()),
    )
    ws.save(cand)
    return ws, cand


@pytest.fixture
def example_ws(tmp_path) -> tuple[Workspace, Candidate]:
    """(Workspace, Candidate) for the worked example, in a temp dir."""
    return build_example_ws(tmp_path / "click-bytesize-type")


@pytest.fixture
def example_wrong_patches() -> Path:
    return EXAMPLE_EVIDENCE / "wrong_patches"
