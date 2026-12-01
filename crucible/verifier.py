"""The task verifier files (test.sh, grade.py, parser.py, canary) and helpers.

templates/tests/ is the single source of truth: these files were tested in
the starter kit, and every task ships byte-identical copies of them.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
from pathlib import Path

from jinja2 import Template

from crucible.config import TEMPLATES

VERIFIER_FILES = ("test.sh", "grade.py", "parser.py")
_parser = None


def _parser_module():
    global _parser
    if _parser is None:
        spec = importlib.util.spec_from_file_location(
            "crucible_junit_parser", TEMPLATES / "tests" / "parser.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        # Publish only once loaded: run_many's threads call this at the same
        # time, and a half-loaded module has no parse_junit yet.
        _parser = module
    return _parser


def parse_junit(path: str | Path) -> dict[str, str]:
    """{test id: status}, with the same parser the shipped grader uses."""
    return _parser_module().parse_junit(str(path))


def status_digest(statuses: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(statuses, sort_keys=True).encode()).hexdigest()


def canary_nonce(seed: int, candidate_id: str) -> str:
    """Per-task random-looking but reproducible canary name."""
    return hashlib.sha256(f"{seed}:{candidate_id}".encode()).hexdigest()[:6]


def canary_file_name(nonce: str) -> str:
    return f"test_zz_canary_{nonce}.py"


def render_canary(nonce: str) -> str:
    src = (TEMPLATES / "tests" / "test_zz_canary.py.j2").read_text()
    return Template(src, keep_trailing_newline=True).render(nonce=nonce)


def write_lf(path: Path, text: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("\r\n", "\n"))
    os.chmod(path, 0o755 if executable else 0o644)


def verifier_file(name: str, templates_dir: Path | None = None) -> str:
    """A verifier file's text: the repository's own copy when its templates
    dir has one (only the runner script differs), else the shared one."""
    own = (templates_dir or TEMPLATES) / "tests" / name
    return (own if own.exists() else TEMPLATES / "tests" / name).read_text()


def assemble_tests_dir(
    dest: Path,
    feature_tests: dict[str, str],
    nonce: str,
    fail_to_pass: list[str] | None = None,
    pass_to_pass: list[str] | None = None,
    canary: list[str] | None = None,
    templates_dir: Path | None = None,
) -> Path:
    """Write a complete tests/ directory: verifier scripts, hidden feature
    tests, the canary, and the test lists when they are known."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for name in VERIFIER_FILES:
        write_lf(dest / name, verifier_file(name, templates_dir), name.endswith(".sh"))
    for name, content in sorted(feature_tests.items()):
        write_lf(dest / name, content)
    write_lf(dest / canary_file_name(nonce), render_canary(nonce))
    for name, ids in (
        ("fail_to_pass", fail_to_pass),
        ("pass_to_pass", pass_to_pass),
        ("canary", canary),
    ):
        if ids is not None:
            write_lf(dest / f"{name}.json", json.dumps(ids, indent=0) + "\n")
    return dest
