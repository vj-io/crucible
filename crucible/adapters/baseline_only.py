"""Shared body of the adapters that only support the baseline stage.

They prove that switching repository means one adapter plus a config block:
the image build, the three suite runs and the JUnit parsing all go through
the same code as click. Every hook the later stages call raises
NotImplementedError("baseline stage only") until the adapter fills it in;
docs/ADAPTERS.md says what each one must do.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterable
from pathlib import Path

from crucible.adapters.base import CodeMap, DockerContext, Mutant, Subsystem, init_git
from crucible.config import PROMPTS, ROOT, load_config

STAGE = "baseline stage only"


class BaselineOnlyAdapter:
    name: str
    language: str
    runner_log: str  # set by each subclass: the log its test.sh writes
    app_dir = "/app"
    # Extra Dockerfile.j2 variables (tool versions pinned in the adapter).
    dockerfile_extra: dict = {}

    def __init__(self) -> None:
        rc = load_config().repo_config(self.name)
        self.repo_url = rc.url
        self.license = rc.license
        self.base_commit = rc.base_commit
        self.base_version = rc.base_version
        self.source_dirs = rc.source_dirs
        self.base_image = rc.base_image
        self.system_packages = rc.system_packages
        self.install = rc.install
        self.artifact_paths = rc.artifact_paths
        self.test_dir = rc.test_dir
        self.expected_baseline_passed = rc.expected_baseline_passed
        self.clone = ROOT / "repos" / self.name
        # Repository-specific Dockerfile.j2 and test.sh live here.
        self.templates_dir = ROOT / "templates" / self.name
        self.prompts_dir = PROMPTS / self.name

    def checkout(self, dest: Path, commit: str | None = None) -> Path:
        """`git archive` of the pinned commit into `dest` (created; no .git)."""
        dest.mkdir(parents=True, exist_ok=False)
        archive = subprocess.Popen(
            ["git", "-C", str(self.clone), "archive", commit or self.base_commit],
            stdout=subprocess.PIPE,
        )
        subprocess.run(["tar", "-x", "-C", str(dest)], stdin=archive.stdout, check=True)
        if archive.wait() != 0:
            raise RuntimeError(
                f"git archive failed: is {self.base_commit} in {self.clone}?"
            )
        return dest

    def dockerfile_context(self) -> DockerContext:
        return DockerContext(
            base_image=self.base_image,
            system_packages=self.system_packages,
            install=self.install,
            repo_url=self.repo_url,
            base_commit=self.base_commit,
            extra=dict(self.dockerfile_extra),
        )

    def parse_results(self, report_path: str) -> dict[str, str]:
        from crucible.verifier import parse_junit

        return parse_junit(report_path)

    def source_pathspecs(self) -> list[str]:
        return list(self.source_dirs)

    def git_checkout(self, dest: Path, commit: str | None = None) -> Path:
        return init_git(self.checkout(dest, commit))

    # --- hooks of the later stages: not implemented yet ----------------------

    @property
    def subsystems(self) -> list[Subsystem]:
        raise NotImplementedError(STAGE)

    @property
    def feature_test_glob(self) -> str:
        raise NotImplementedError(STAGE)

    @property
    def container_test_command(self) -> str:
        raise NotImplementedError(STAGE)

    @property
    def forbidden_pattern(self) -> str:
        raise NotImplementedError(STAGE)

    def novelty_pathspecs(self) -> list[str]:
        raise NotImplementedError(STAGE)

    def quick_test_command(self, files: list[str]) -> str:
        raise NotImplementedError(STAGE)

    def host_env(self, checkout: Path) -> dict[str, str]:
        raise NotImplementedError(STAGE)

    def host_test_argv(self, checkout: Path) -> list[str]:
        raise NotImplementedError(STAGE)

    def normalize_test_id(self, test_id: str) -> str:
        raise NotImplementedError(STAGE)

    def feature_test_name(self, slug: str) -> str:
        raise NotImplementedError(STAGE)

    def render_canary(self, tests: list[tuple[str, str]]) -> str:
        raise NotImplementedError(STAGE)

    def test_in_file(self, test_id: str, file_name: str) -> bool:
        raise NotImplementedError(STAGE)

    def test_names(self, source: str) -> list[str]:
        raise NotImplementedError(STAGE)

    def tagged_for(self, test_id: str, requirement: str) -> bool:
        raise NotImplementedError(STAGE)

    def names_used(self, source: str) -> set[str]:
        raise NotImplementedError(STAGE)

    def code_map(self, checkout: Path) -> CodeMap:
        raise NotImplementedError(STAGE)

    def seed_ideas(self) -> list[dict[str, str]]:
        raise NotImplementedError(STAGE)

    def defined_names(self, ref: str) -> set[str]:
        raise NotImplementedError(STAGE)

    def changed_symbols(self, patch: str) -> set[str]:
        raise NotImplementedError(STAGE)

    def foreign_imports(self, line: str) -> list[str]:
        raise NotImplementedError(STAGE)

    def private_names(self, line: str) -> list[str]:
        raise NotImplementedError(STAGE)

    def novelty_probes(self, names: list[str]) -> list[str]:
        raise NotImplementedError(STAGE)

    def mutate(
        self, patched: Path, patch: str, max_mutants: int, seed: int
    ) -> Iterable[Mutant]:
        raise NotImplementedError(STAGE)

    def tamper_probes(self, scratch: Path) -> dict[str, dict]:
        raise NotImplementedError(STAGE)
