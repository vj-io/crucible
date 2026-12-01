"""F14 packaging: layout, modes, task.toml, determinism, and harbor lint."""

from __future__ import annotations

import os
import tomllib

import pytest
from conftest import EXAMPLE, build_example_ws

from crucible.adapters import get_adapter
from crucible.config import Dirs, load_config
from crucible.gates.harbor_matrix import lint_gate
from crucible.models import GateResult
from crucible.sandbox import render_verifier_dockerfile
from crucible.stages import harbor
from crucible.stages.package import package, package_hash

ID = "click-bytesize-type"


@pytest.fixture
def packaged(tmp_path):
    dirs = Dirs(out=tmp_path)
    ws, cand = build_example_ws(dirs.work / ID)
    cand.status = "shipped"
    cand.gates = [
        GateResult(gate="G1 fail-to-pass", group="sound", priority="must", passed=True)
    ]
    ws.save(cand)
    (task,) = package(get_adapter("click"), load_config(), dirs)
    return dirs, task


def test_layout_and_modes(packaged):
    _, task = packaged
    files = sorted(
        p.relative_to(task).as_posix() for p in task.rglob("*") if p.is_file()
    )
    for f in (
        "instruction.md",
        "task.toml",
        "environment/Dockerfile",
        "solution/solve.sh",
        "solution/solution.patch",
        "tests/Dockerfile",
        "tests/test.sh",
        "tests/grade.py",
        "tests/parser.py",
        "tests/test_bytesize_feature.py",
        "tests/test_zz_canary_7f3a9c.py",
        "tests/fail_to_pass.json",
        "tests/pass_to_pass.json",
        "tests/canary.json",
        "certificate.json",
    ):
        assert f in files, f
    for f in files:
        mode = os.stat(task / f).st_mode & 0o777
        assert mode == (0o755 if f.endswith(".sh") else 0o644), f
        assert b"\r" not in (task / f).read_bytes(), f
    assert "COPY" not in (task / "environment/Dockerfile").read_text()


def test_task_toml(packaged):
    _, task = packaged
    t = tomllib.loads((task / "task.toml").read_text())
    adapter = get_adapter("click")
    assert t["schema_version"] == "1.4" and t["artifacts"] == [adapter.artifact_path]
    assert t["task"]["name"] == f"crucible/{ID}"
    m = t["metadata"]
    assert m["base_commit"] == adapter.base_commit and len(m["base_commit"]) == 40
    assert (m["repository"], m["license"]) == (adapter.repo_url, adapter.license)
    assert (m["change_kind"], m["subsystem"], m["depth"]) == (
        "new-public-api",
        "param-types",
        "isolated",
    )
    assert m["difficulty"] == "unknown"
    assert t["verifier"]["environment_mode"] == "separate"
    assert t["agent"]["user"] == "agent"


def test_tests_dockerfile_is_the_sandbox_image(packaged):
    _, task = packaged
    text = (task / "tests/Dockerfile").read_text()
    kept = [x for x in text.splitlines() if not x.strip().startswith("COPY ")]
    assert "\n".join(kept) + "\n" == render_verifier_dockerfile(get_adapter("click"))
    assert text.rstrip().endswith("COPY . /tests/")


def test_hash_is_reproducible_and_excludes_certificate(packaged):
    dirs, task = packaged
    h = package_hash(task)
    cert = (task / "certificate.json").read_text()
    assert f'"package_sha256": "{h}"' in cert
    package(get_adapter("click"), load_config(), dirs, ids=[ID])
    assert package_hash(task) == h and (task / "certificate.json").read_text() == cert
    (task / "certificate.json").write_text("{}")
    assert package_hash(task) == h
    (task / "instruction.md").write_text((task / "instruction.md").read_text() + " ")
    assert package_hash(task) != h


def test_harbor_lint_clean_on_package_and_not_on_kit_example(packaged):
    _, task = packaged
    assert lint_gate(harbor.lint(task)).passed is True
    # Negative control: the kit's hand-built example still has unpinned
    # images and no agent user, which --select ALL reports.
    g = lint_gate(harbor.lint(EXAMPLE))
    assert g.passed is False and g.metrics["findings_all"] == 3
