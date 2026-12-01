"""Shared body of the adapters that only support the baseline stage.

They prove that switching repository means one adapter plus a config block:
the image build, the three suite runs and the JUnit parsing all go through
the same code as click. Task generation (code map, mutation, probes) is not
implemented, because the official guide takes one repository per submission.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterable
from pathlib import Path

from crucible.adapters.base import CodeMap, DockerContext, Mutant
from crucible.config import ROOT, load_config


class BaselineOnlyAdapter:
    name: str
    language: str
    app_dir = "/app"
    package_init = ""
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
        self.artifact_path = rc.artifact_path
        self.test_dir = rc.test_dir
        self.expected_baseline_passed = rc.expected_baseline_passed
        self.clone = ROOT / "repos" / self.name
        # Repository-specific Dockerfile.j2 and test.sh live here.
        self.templates_dir = ROOT / "templates" / self.name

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

    def code_map(self, checkout: Path) -> CodeMap:
        """Baseline stage only."""
        raise NotImplementedError("baseline stage only")

    def mutate(
        self, patched: Path, patch: str, max_mutants: int, seed: int
    ) -> Iterable[Mutant]:
        """Baseline stage only."""
        raise NotImplementedError("baseline stage only")

    def novelty_probes(self, names: list[str]) -> list[str]:
        """Baseline stage only."""
        raise NotImplementedError("baseline stage only")
