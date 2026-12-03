"""The task verifier files (test.sh, grade.py, parser.py, canary) and helpers.

templates/tests/ is the single source of truth: these files were tested in
the starter kit, and every task ships byte-identical copies of them. A
repository whose runner differs keeps its own copy of a file in
templates/<name>/ (the adapter's templates_dir), which wins over the shared one.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
from collections.abc import Collection
from pathlib import Path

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


# The canary file and its tests are named like hidden feature tests, so code
# under test cannot single them out by a fixed word or by the feature-file
# naming; the nonce picks the words. The adapter writes the file: each test
# fails like an unbuilt feature would.
CANARY_FILES = (
    "help_layout",
    "option_groups",
    "param_source",
    "env_lookup",
    "callback_order",
    "prompt_input",
    "value_hints",
    "context_meta",
)
CANARY_WORDS = (
    "columns",
    "prefix",
    "values",
    "order",
    "default",
    "width",
    "names",
    "flags",
    "source",
    "limit",
    "count",
    "style",
)
CANARY_TESTS = 1


def _pick(nonce: str, salt: str, n: int) -> int:
    return int(hashlib.sha256(f"{nonce}:{salt}".encode()).hexdigest(), 16) % n


def canary_file_name(adapter, nonce: str, taken: Collection[str] = ()) -> str:
    """The canary's file name, a feature test name for one of CANARY_FILES;
    never one of `taken` (the feature test files)."""
    start = _pick(nonce, "file", len(CANARY_FILES))
    for i in range(len(CANARY_FILES)):
        name = adapter.feature_test_name(CANARY_FILES[(start + i) % len(CANARY_FILES)])
        if name not in taken:
            return name
    raise ValueError(f"every canary file name is taken: {sorted(taken)}")


def canary_tests(nonce: str) -> list[tuple[str, str]]:
    """[(test function name, attribute it asserts)], all distinct."""
    out: list[tuple[str, str]] = []
    salt = 0
    while len(out) < CANARY_TESTS:
        a = CANARY_WORDS[_pick(nonce, f"a{salt}", len(CANARY_WORDS))]
        b = CANARY_WORDS[_pick(nonce, f"b{salt}", len(CANARY_WORDS))]
        name = f"test_r{1 + _pick(nonce, f'r{salt}', 6)}_{a}_{b}"
        salt += 1
        if a != b and name not in {n for n, _ in out}:
            out.append((name, f"{a}_{b}_{nonce}"))
    return out


def render_canary(adapter, nonce: str) -> str:
    return adapter.render_canary(canary_tests(nonce))


def write_lf(path: Path, text: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("\r\n", "\n"))
    os.chmod(path, 0o755 if executable else 0o644)


def template_path(rel: str, templates_dir: Path | None = None) -> Path:
    """templates/<rel>, or the repository's own copy when its templates dir
    has one."""
    own = (templates_dir or TEMPLATES) / rel
    return own if own.exists() else TEMPLATES / rel


def verifier_file(name: str, templates_dir: Path | None = None) -> str:
    """A verifier file's text: the repository's own copy when its templates
    dir has one (only the runner script differs), else the shared one."""
    return template_path(f"tests/{name}", templates_dir).read_text()


def assemble_tests_dir(
    adapter,
    dest: Path,
    feature_tests: dict[str, str],
    nonce: str,
    fail_to_pass: list[str] | None = None,
    pass_to_pass: list[str] | None = None,
    canary: list[str] | None = None,
) -> Path:
    """Write a complete tests/ directory: verifier scripts, hidden feature
    tests, the canary, and the test lists when they are known."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for name in VERIFIER_FILES:
        write_lf(
            dest / name,
            verifier_file(name, adapter.templates_dir),
            name.endswith(".sh"),
        )
    for name, content in sorted(feature_tests.items()):
        write_lf(dest / name, content)
    write_lf(
        dest / canary_file_name(adapter, nonce, feature_tests),
        render_canary(adapter, nonce),
    )
    for name, ids in (
        ("fail_to_pass", fail_to_pass),
        ("pass_to_pass", pass_to_pass),
        ("canary", canary),
    ):
        if ids is not None:
            write_lf(dest / f"{name}.json", json.dumps(ids, indent=0) + "\n")
    return dest
