"""The repository adapter: everything that depends on the repository.

A new repository is one new module here plus a block in config/crucible.yaml.
Nothing outside crucible/adapters/ may name the project, its test runner or
its source layout (CLAUDE.md rule 10).
"""

from __future__ import annotations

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


class RepoAdapter(Protocol):
    name: str  # "click"
    language: str  # "python"
    repo_url: str
    license: str  # SPDX id, copied into task.toml
    base_commit: str
    base_version: str
    source_dirs: list[str]  # ["src/click"]; what an agent may change
    artifact_path: str  # "/app/src": what crosses to the separate verifier
    app_dir: str  # "/app": the checkout inside the images
    test_dir: str  # "tests"
    package_init: str  # file the tamper probes inject into: "src/click/__init__.py"

    def checkout(self, dest: Path) -> Path:
        """Materialise the baseline commit at `dest` (no .git) and return it."""

    def dockerfile_context(self) -> DockerContext: ...

    def test_command(self, junit_path: str) -> list[str]:
        """Command that runs the whole suite and writes a JUnit report."""

    def parse_results(self, report_path: str) -> dict[str, str]:
        """test id -> passed | failed | error | skipped."""

    def code_map(self, checkout: Path) -> CodeMap: ...

    def mutate(
        self, patched: Path, patch: str, max_mutants: int, seed: int
    ) -> Iterable[Mutant]:
        """Mutants of the lines `patch` adds, generated in the patched checkout."""

    def novelty_probes(self, names: list[str]) -> list[str]:
        """Regexes that find each new name or flag in source text."""

    def feature_test_name(self, slug: str) -> str:
        """File name for a candidate's hidden tests, e.g. test_<slug>_feature.py."""

    def source_pathspecs(self) -> list[str]:
        """git pathspecs for the source an agent may change (used for diffs)."""

    def quick_test_command(self, files: list[str]) -> str:
        """Shell words that run only the given hidden feature test files."""

    def novelty_pathspecs(self) -> list[str]:
        """git pathspecs searched for a candidate's new names (source and docs)."""
