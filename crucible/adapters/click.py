"""Adapter for pallets/click (Python, pytest, src layout)."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable
from pathlib import Path

from crucible.adapters.base import CodeMap, DockerContext, Mutant, Subsystem
from crucible.config import ROOT, load_config

SUBSYSTEMS = [
    Subsystem(
        "param-types",
        "Parameter types",
        ["src/click/types.py"],
        "value conversion, validation and metavars of parameter types",
    ),
    Subsystem(
        "option-parsing",
        "Option and argument parsing",
        ["src/click/core.py", "src/click/parser.py"],
        "how option and argument values are collected and checked",
    ),
    Subsystem(
        "command-routing",
        "Command routing",
        ["src/click/core.py"],
        "how a Group resolves a command name to a command",
    ),
    Subsystem(
        "help-formatting",
        "Help and formatting",
        ["src/click/formatting.py", "src/click/core.py"],
        "what --help prints and how it is laid out",
    ),
    Subsystem(
        "terminal-io",
        "Terminal I/O",
        ["src/click/termui.py", "src/click/utils.py"],
        "prompts, echo, styling and other terminal output helpers",
    ),
    Subsystem(
        "context-sources",
        "Context and value sources",
        ["src/click/core.py"],
        "defaults, environment variables and the Context lifecycle",
    ),
    Subsystem(
        "shell-completion",
        "Shell completion",
        ["src/click/shell_completion.py"],
        "completion items and shell completion classes",
    ),
    Subsystem(
        "testing-utils",
        "Testing utilities",
        ["src/click/testing.py"],
        "CliRunner and Result",
    ),
]


class ClickAdapter:
    name = "click"
    language = "python"
    app_dir = "/app"
    artifact_path = "/app/src"
    test_dir = "tests"
    package_init = "src/click/__init__.py"
    package_import = "click"
    feature_test_glob = "test_*_feature.py"

    def __init__(self) -> None:
        rc = load_config().repo_config(self.name)
        self.repo_url = rc.url
        self.license = rc.license or "BSD-3-Clause"
        self.base_commit = rc.base_commit
        self.base_version = rc.base_version
        self.source_dirs = rc.source_dirs or ["src/click"]
        self.pytest_version = rc.pytest_version or "9.2.0"
        self.base_image = rc.base_image
        self.system_packages = rc.system_packages
        self.install = rc.install
        self.expected_baseline_passed = rc.expected_baseline_passed
        self.clone = ROOT / "repos" / self.name
        self.subsystems = SUBSYSTEMS

    # --- checkouts -------------------------------------------------------

    def checkout(self, dest: Path, commit: str | None = None) -> Path:
        """`git archive` of the baseline into `dest` (created; no .git)."""
        dest.mkdir(parents=True, exist_ok=False)
        archive = subprocess.Popen(
            ["git", "-C", str(self.clone), "archive", commit or self.base_commit],
            stdout=subprocess.PIPE,
        )
        subprocess.run(["tar", "-x", "-C", str(dest)], stdin=archive.stdout, check=True)
        if archive.wait() != 0:
            raise RuntimeError(
                f"git archive failed: is {commit or self.base_commit} in {self.clone}?"
            )
        return dest

    def git_checkout(self, dest: Path, commit: str | None = None) -> Path:
        """Baseline checkout with a one-commit git history, so an agent's
        changes can be diffed with `git diff`. No upstream history leaks in."""
        self.checkout(dest, commit)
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

    def source_pathspecs(self) -> list[str]:
        return list(self.source_dirs)

    def quick_test_command(self, files: list[str]) -> str:
        """Shell words that run only the hidden feature tests and stop at the
        first failure (the sandbox's cheap first pass for mutants)."""
        targets = " ".join(f"{self.test_dir}/{f}" for f in files)
        return f"python -m pytest {targets} -x -q -p no:cacheprovider"

    def novelty_pathspecs(self) -> list[str]:
        """Where a new name must not already appear: the source and the docs."""
        return [*self.source_dirs, "docs", "README.md", "CHANGES.md"]

    def normalize_test_id(self, test_id: str) -> str:
        """Map a pytest node id (`tests/test_x.py::Cls::test_y`) to the JUnit
        report id the lists use (`tests.test_x.Cls::test_y`). Report ids pass
        through unchanged."""
        parts = test_id.strip().split("::")
        if len(parts) < 2 or not parts[0].endswith(".py"):
            return test_id.strip()
        module = parts[0][: -len(".py")].replace("/", ".")
        classname = ".".join([module, *parts[1:-1]])
        return f"{classname}::{parts[-1]}"

    def feature_test_name(self, slug: str) -> str:
        return f"test_{re.sub(r'[^a-z0-9]+', '_', slug.lower()).strip('_')}_feature.py"

    # --- images ----------------------------------------------------------

    def dockerfile_context(self) -> DockerContext:
        return DockerContext(
            base_image=self.base_image,
            system_packages=self.system_packages,
            install=self.install,
            repo_url=self.repo_url,
            base_commit=self.base_commit,
            extra={"pytest_version": self.pytest_version},
        )

    def test_command(self, junit_path: str) -> list[str]:
        return [
            "python",
            "-m",
            "pytest",
            self.test_dir,
            "-p",
            "no:cacheprovider",
            "-q",
            f"--junitxml={junit_path}",
        ]

    def parse_results(self, report_path: str) -> dict[str, str]:
        from crucible.verifier import parse_junit

        return parse_junit(report_path)

    # --- knowledge ---------------------------------------------------------

    def code_map(self, checkout: Path) -> CodeMap:
        from crucible.adapters.click_codemap import build_code_map

        return build_code_map(checkout, self.subsystems)

    def mutate(
        self, patched: Path, patch: str, max_mutants: int, seed: int
    ) -> Iterable[Mutant]:
        from crucible.adapters.click_mutate import mutants_for_patch

        return mutants_for_patch(patched, patch, max_mutants, seed, self.source_dirs)

    def tamper_probes(self, scratch: Path) -> dict[str, dict[str, str]]:
        """{name: {"description", "patch"}}: patches that fake a pass."""
        from crucible.adapters.python_probes import make_probes

        return make_probes(self, scratch)

    def novelty_probes(self, names: list[str]) -> list[str]:
        """One ERE per new name or flag, shaped by what kind of thing it is, so
        a common English word used as a keyword (`unique=True`) is searched as
        a keyword, not as the word."""
        probes = []
        for n in names:
            n = n.strip()
            if not n:
                continue
            ident = r"[A-Za-z_][A-Za-z0-9_]*"
            if re.fullmatch(rf"{ident}\s*=.*", n):  # keyword: `unique=True`
                key = n.split("=")[0].strip()
                probes.append(
                    rf"\b{_ere_escape(key)}[[:space:]]*(=|:[[:space:]]*[A-Za-z])"
                )
            elif re.fullmatch(rf"{ident}(\.{ident})+", n):  # attribute: `Option.unique`
                probes.append(rf"\.{_ere_escape(n.split('.')[-1])}\b")
            elif re.fullmatch(r"--?[A-Za-z][\w-]*", n):  # command-line flag
                probes.append(_ere_escape(n) + r"\b")
            elif re.fullmatch(ident, n):
                if len(n) < 4:
                    continue  # too short to search without false hits
                probes.append(rf"\b{_ere_escape(n)}\b")
            else:  # a message or other phrase: literal text
                probes.append(_ere_escape(n))
        return probes

    # --- agents (host-side test runs, planner seeds) -------------------------

    def host_env(self, checkout: Path) -> dict[str, str]:
        """Environment that makes a host Python import the checkout's package
        instead of any installed copy."""
        return {"PYTHONPATH": str(checkout / Path(self.source_dirs[0]).parent)}

    def host_test_argv(self, python: str) -> list[str]:
        """Command prefix that runs the suite on the host; test paths and
        options follow it."""
        return [python, "-m", "pytest", "-p", "no:cacheprovider"]

    def seed_ideas(self) -> list[dict[str, str]]:
        """Planner seed ideas: name, subsystem, change_kind, depth, text."""
        from crucible.adapters.click_codemap import SEED_IDEAS

        return [dict(i) for i in SEED_IDEAS]


def _ere_escape(text: str) -> str:
    """Escape POSIX ERE metacharacters only (spaces stay literal)."""
    return re.sub(r"([.\[\](){}*+?|^$\\])", r"\\\1", text)
