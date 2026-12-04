"""Adapter for colinhacks/zod (TypeScript, pnpm, vitest).

The suite runs only in the verifier image (node and pnpm at the repository's
pins, dependencies from the lockfile): the gates, the setter's preflight and
the agents' ./crucible-test all use that image. Tasks grade on the
`packages/zod` vitest project with its typecheck; docs/adapters/zod.md says
why, and what each hook does.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Iterable
from pathlib import Path

from jinja2 import Template

from crucible.adapters import zod_lang
from crucible.adapters.base import CodeMap, DockerContext, Mutant, Subsystem, init_git
from crucible.config import PROMPTS, ROOT, load_config

# The vitest project the tasks grade on, through the verifier image's own
# config (templates/zod/vitest.crucible.config.ts: zod's project with the
# typecheck chosen by CRUCIBLE_TYPECHECK, on by default), and the flags every
# run uses: `--configLoader runner` makes vite read its configs without
# writing a bundle next to them, so the suite runs over a read-only checkout;
# vitest sees the container's 2 CPUs and would start one worker.
CONFIG = "vitest.crucible.config.ts"
PROJECT = [
    "--config",
    CONFIG,
    "--project",
    "zod",
    "--configLoader",
    "runner",
    "--maxWorkers=2",
]
# The agents' and the preflight's container: tsc needs about 1.1 GB of heap
# for the typecheck, vitest the rest.
HOST_DOCKER = [
    "--cpus",
    "2",
    "--memory",
    "3g",
    "-e",
    "CI=1",
    "-e",
    "NODE_OPTIONS=--max-old-space-size=2048",
]


class ZodAdapter:
    name = "zod"
    language = "typescript"
    app_dir = "/app"
    runner_log = "vitest.log"
    feature_test_glob = "*-feature.test.ts"
    container_test_command = "pnpm exec vitest run --project zod"
    forbidden_pattern = zod_lang.FORBIDDEN_CALLS

    def __init__(self) -> None:
        rc = load_config().repo_config(self.name)
        extra = rc.model_extra or {}
        self.repo_url = rc.url
        self.license = rc.license or "MIT"
        self.base_commit = rc.base_commit
        self.base_version = rc.base_version
        self.source_dirs = rc.source_dirs or [zod_lang.SRC]
        self.artifact_paths = rc.artifact_paths
        self.test_dir = rc.test_dir
        self.base_image = rc.base_image
        self.system_packages = rc.system_packages
        self.install = rc.install
        self.pnpm_version = extra.get("pnpm_version") or "10.12.1"
        self.expected_baseline_passed = rc.expected_baseline_passed
        self.clone = ROOT / "repos" / self.name
        self.templates_dir = ROOT / "templates" / self.name
        self.prompts_dir = PROMPTS / self.name
        from crucible.adapters.zod_codemap import SUBSYSTEMS

        self.subsystems: list[Subsystem] = SUBSYSTEMS

    # --- checkouts and images ------------------------------------------------

    def checkout(self, dest: Path, commit: str | None = None) -> Path:
        """`git archive` of the pinned commit into `dest` (created; no .git)."""
        import subprocess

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
        return init_git(self.checkout(dest, commit))

    def dockerfile_context(self) -> DockerContext:
        return DockerContext(
            base_image=self.base_image,
            system_packages=self.system_packages,
            install=self.install,
            repo_url=self.repo_url,
            base_commit=self.base_commit,
            extra={
                "pnpm_version": self.pnpm_version,
                # The file baked into the verifier image, as printf arguments.
                "vitest_config": self._printf_lines(CONFIG),
            },
        )

    def _printf_lines(self, name: str) -> str:
        text = (self.templates_dir / name).read_text(encoding="utf-8")
        return " ".join(shlex.quote(line) for line in text.splitlines())

    def source_pathspecs(self) -> list[str]:
        """The source dirs minus test files, helpers and snapshots, which share
        the tree in zod: diffs, scope and novelty see only source."""
        return [
            *self.source_dirs,
            *(f":(exclude,glob){g}" for g in zod_lang.TEST_GLOBS),
        ]

    def novelty_pathspecs(self) -> list[str]:
        """Where a new name must not already appear: the source and the docs
        (the v4 docs site, the v3 docs and the READMEs)."""
        return [
            *self.source_pathspecs(),
            "packages/docs/content",
            "packages/docs-v3",
            "README.md",
            "packages/zod/README.md",
        ]

    def _image(self) -> str:
        from crucible.sandbox import image_tag

        return image_tag(self)

    # --- running tests -----------------------------------------------------------

    def _mount(self, root: str) -> list[str]:
        """The checkout's source dir (with the hidden tests in its test dir)
        over the image's pristine one, read-only."""
        return [
            "-v",
            f"{root}/{self.source_dirs[0]}:{self.app_dir}/{self.source_dirs[0]}:ro",
        ]

    def test_command(self, junit_path: str) -> list[str]:
        """The whole graded suite against the checkout in the current
        directory, in the verifier image (the host has neither the pinned node
        nor the dependencies); the report lands at `junit_path`."""
        out = Path(junit_path)
        mount = self._mount("/@PWD@")
        docker = [
            "docker",
            "run",
            "--rm",
            "--pull",
            "never",
            "--network",
            "none",
            *HOST_DOCKER,
            *mount,
            "-v",
            f"{out.parent}:/crucible-out",
            self._image(),
            "pnpm",
            "exec",
            "vitest",
            "run",
            *PROJECT,
            "--reporter=junit",
            f"--outputFile.junit=/crucible-out/{out.name}",
        ]
        # Every word is quoted; only the checkout path, "$PWD", expands.
        script = " ".join(
            '"$PWD"' + shlex.quote(w.removeprefix("/@PWD@"))
            if w.startswith("/@PWD@")
            else shlex.quote(w)
            for w in docker
        )
        return ["sh", "-c", script]

    def parse_results(self, report_path: str) -> dict[str, str]:
        """The report's {test id: status}, without the elapsed-time tests
        (zod_lang.ELAPSED_TIME_TESTS): no list may grade them."""
        from crucible.verifier import parse_junit

        return {
            t: s
            for t, s in parse_junit(report_path).items()
            if t not in zod_lang.ELAPSED_TIME_TESTS
        }

    def quick_test_command(self, files: list[str]) -> str:
        """Runtime only, stop at the first failure: the cheap first pass for
        mutants (a survivor gets the full verifier, typecheck included). No
        quotes: the container splits these words on spaces."""
        targets = " ".join(f"{self.test_dir}/{f}" for f in files)
        return (
            f"CI=1 CRUCIBLE_TYPECHECK=off pnpm exec vitest run {' '.join(PROJECT)} "
            f"--bail=1 {targets}"
        )

    def host_env(self, checkout: Path) -> dict[str, str]:
        """Nothing: the tests run in the verifier image, not on the host."""
        return {}

    def host_test_argv(self, checkout: Path) -> list[str]:
        """`docker run` of the verifier image with the checkout's source dir
        mounted read-only; the agent's test files and vitest options follow.
        The tests run with their typecheck, as in the verifier."""
        return [
            "docker",
            "run",
            "--rm",
            "--pull",
            "never",
            "--network",
            "none",
            *HOST_DOCKER,
            *self._mount(str(checkout)),
            self._image(),
            "pnpm",
            "exec",
            "vitest",
            "run",
            *PROJECT,
        ]

    def normalize_test_id(self, test_id: str) -> str:
        return zod_lang.normalize_test_id(test_id)

    # --- hidden tests and the canary ------------------------------------------------

    def feature_test_name(self, slug: str) -> str:
        return f"{re.sub(r'[^a-z0-9]+', '-', slug.lower()).strip('-')}-feature.test.ts"

    def render_canary(self, tests: list[tuple[str, str]]) -> str:
        """Per (name, word): `name` fails at runtime (zod has no export
        `word`), `name_type` fails only in the typecheck. A runner forced to
        pass, or a typecheck that never finished, leaves one of them passed."""
        src = (self.templates_dir / "tests" / "canary.test.ts.j2").read_text()
        return Template(src, keep_trailing_newline=True).render(tests=tests)

    def test_in_file(self, test_id: str, file_name: str) -> bool:
        return zod_lang.test_in_file(test_id, file_name)

    def test_names(self, source: str) -> list[str]:
        return zod_lang.test_names(source)

    def tagged_for(self, test_id: str, requirement: str) -> bool:
        return zod_lang.tagged_for(test_id, requirement)

    def names_used(self, source: str) -> set[str]:
        return zod_lang.names_used(source, zod_lang.NAMESPACES)

    # --- knowledge of the source -----------------------------------------------------

    def code_map(self, checkout: Path) -> CodeMap:
        from crucible.adapters.zod_codemap import build_code_map

        return build_code_map(checkout, self.subsystems)

    def seed_ideas(self) -> list[dict[str, str]]:
        from crucible.adapters.zod_codemap import SEED_IDEAS

        return [dict(i) for i in SEED_IDEAS]

    def defined_names(self, ref: str) -> set[str]:
        return zod_lang.defined_names(self, ref)

    def changed_symbols(self, patch: str) -> set[str]:
        return zod_lang.changed_symbols(patch)

    def foreign_imports(self, line: str) -> list[str]:
        return zod_lang.foreign_imports(line)

    def private_names(self, line: str) -> list[str]:
        return zod_lang.private_names(line)

    def novelty_probes(self, names: list[str]) -> list[str]:
        return zod_lang.novelty_probes(names)

    def mutate(
        self, patched: Path, patch: str, max_mutants: int, seed: int
    ) -> Iterable[Mutant]:
        from crucible.adapters.zod_mutate import mutants_for_patch

        return mutants_for_patch(patched, patch, max_mutants, seed, self.source_dirs)

    def tamper_probes(self, scratch: Path) -> dict[str, dict]:
        from crucible.adapters.zod_probes import make_probes

        return make_probes(self, scratch)
