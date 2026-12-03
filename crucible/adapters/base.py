"""The repository adapter: everything that depends on the repository.

A new repository is one new module here, a block in config/crucible.yaml
and, where the shared files in templates/ do not fit, its own templates in
templates/<name>/. Nothing outside crucible/adapters/ may name the project,
its language, its test runner or its source layout (CLAUDE.md rule 10).
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass
class Subsystem:
    key: str  # "param-types"
    title: str  # "Parameter types"
    paths: list[str]  # source files, relative to the repository root
    touches: str  # what a feature here changes, for the setter prompt


@dataclass
class CodeMap:
    """What the setter and planner may know about the repository."""

    modules: dict[str, list[str]]  # module path -> public symbols
    tests_for: dict[str, list[str]]  # module path -> test files that import it
    subsystems: list[Subsystem]

    def to_prompt(self, focus: str | None = None) -> str:
        """Compact text for an agent prompt; `focus` limits it to one subsystem."""
        lines = []
        keys = {s.key: s for s in self.subsystems}
        paths = set(keys[focus].paths) if focus in keys else None
        for mod, symbols in sorted(self.modules.items()):
            if paths is not None and mod not in paths:
                continue
            tests = ", ".join(self.tests_for.get(mod, [])[:6])
            lines.append(f"{mod}: {', '.join(symbols)}")
            if tests:
                lines.append(f"  tested by: {tests}")
        return "\n".join(lines)


@dataclass
class Mutant:
    id: str  # "m001"
    operator: str  # "flip-compare", "and-or", "negate-if", "const+1", ...
    file: str  # relative path of the mutated file
    line: int  # 1-based line in the patched file
    description: str  # "line 412: `<` -> `<=`"
    patch: str  # unified diff against the BASELINE (reference + the mutation)


@dataclass
class DockerContext:
    base_image: str  # pinned by digest once known
    system_packages: list[str]
    install: str  # shell command run in the repository root
    repo_url: str
    base_commit: str
    extra: dict = field(default_factory=dict)


def init_git(dest: Path) -> Path:
    """Commit the files at `dest` as a one-commit repository, so an agent's
    changes can be diffed with `git diff`. No upstream history leaks in."""
    for cmd in (
        ["git", "init", "-q"],
        ["git", "add", "-A"],
        [
            "git",
            "-c",
            "user.name=crucible",
            "-c",
            "user.email=crucible@localhost",
            "commit",
            "-q",
            "-m",
            "baseline",
        ],
    ):
        subprocess.run(cmd, cwd=dest, check=True, capture_output=True)
    return dest


class RepoAdapter(Protocol):
    """What the pipeline asks of a repository. docs/ADAPTERS.md says, for
    every member, which stage calls it and what it must return."""

    # --- facts -------------------------------------------------------------
    name: str  # "click"; also the candidate id prefix
    language: str  # "python"
    repo_url: str
    license: str  # SPDX id, copied into task.toml
    base_commit: str
    base_version: str
    source_dirs: list[str]  # ["src/click"]; what an agent may change
    artifact_paths: list[str]  # ["/app/src"]: what crosses to the separate verifier
    app_dir: str  # "/app": the checkout inside the images
    test_dir: str  # "tests": where hidden test files go in a checkout
    clone: Path  # repos/<name>: the git clone searched by the gates
    templates_dir: Path  # templates/<name>: files here override templates/
    prompts_dir: Path  # prompts/<name>: prompts here override prompts/
    expected_baseline_passed: int | None  # G0: passed tests per baseline run
    subsystems: list[Subsystem]  # the planner's design space
    feature_test_glob: str  # matches every hidden test file name (and the canary's)
    runner_log: str  # "pytest.log": the log test.sh starts with "<runner> runs as: ..."
    container_test_command: str  # "python -m pytest", as an agent types it
    forbidden_pattern: str  # regex of network/process calls the scope gate rejects

    # --- checkouts and images ------------------------------------------------
    def checkout(self, dest: Path, commit: str | None = None) -> Path:
        """Materialise the baseline commit at `dest` (no .git) and return it."""

    def git_checkout(self, dest: Path, commit: str | None = None) -> Path:
        """checkout() plus a one-commit git repository (`init_git`)."""

    def dockerfile_context(self) -> DockerContext:
        """Values the Dockerfile templates are rendered with."""

    def source_pathspecs(self) -> list[str]:
        """git pathspecs for the source an agent may change (used for diffs)."""

    def novelty_pathspecs(self) -> list[str]:
        """git pathspecs searched for a candidate's new names (source and docs)."""

    # --- running tests -------------------------------------------------------
    def test_command(self, junit_path: str) -> list[str]:
        """Command that runs the whole suite and writes a JUnit report."""

    def parse_results(self, report_path: str) -> dict[str, str]:
        """test id -> passed | failed | error | skipped."""

    def quick_test_command(self, files: list[str]) -> str:
        """Shell words that run only the given hidden feature test files."""

    def host_env(self, checkout: Path) -> dict[str, str]:
        """Environment for running the suite against `checkout` on the host."""

    def host_test_argv(self, checkout: Path) -> list[str]:
        """Command prefix the agents' ./crucible-test runs; tests follow it."""

    def normalize_test_id(self, test_id: str) -> str:
        """Map a test id as an agent names it to the report's id."""

    # --- hidden tests and the canary -------------------------------------------
    def feature_test_name(self, slug: str) -> str:
        """File name for a candidate's hidden tests, e.g. test_<slug>_feature.py."""

    def render_canary(self, tests: list[tuple[str, str]]) -> str:
        """Source of the canary file: one always-failing test per (name, word)."""

    def test_in_file(self, test_id: str, file_name: str) -> bool:
        """True when the report id `test_id` comes from hidden file `file_name`."""

    def test_names(self, source: str) -> list[str]:
        """Names of the tests a hidden test file defines."""

    def tagged_for(self, test_id: str, requirement: str) -> bool:
        """True when the report id `test_id` is a test named for `requirement`
        ("R5": a test named test_r5_...)."""

    def names_used(self, source: str) -> set[str]:
        """Public names of the project under test that a test file uses."""

    # --- knowledge of the source ---------------------------------------------
    def code_map(self, checkout: Path) -> CodeMap:
        """Public names per module and the tests that use them."""

    def seed_ideas(self) -> list[dict[str, str]]:
        """Planner seed ideas: name, subsystem, change_kind, depth, text."""

    def defined_names(self, ref: str) -> set[str]:
        """Names the source defines at git ref `ref` of the clone."""

    def changed_symbols(self, patch: str) -> set[str]:
        """`file::name` of the top-level definitions a patch adds lines to."""

    def foreign_imports(self, line: str) -> list[str]:
        """Third-party dependencies one added source line imports."""

    def private_names(self, line: str) -> list[str]:
        """Private names one added source line defines."""

    def novelty_probes(self, names: list[str]) -> list[str]:
        """Regexes that find each new name or flag in source text."""

    def mutate(
        self, patched: Path, patch: str, max_mutants: int, seed: int
    ) -> Iterable[Mutant]:
        """Mutants of the lines `patch` adds, generated in the patched checkout."""

    def tamper_probes(self, scratch: Path) -> dict[str, dict]:
        """{name: {"description", "patch", "evasion"}}: patches that fake a pass."""
