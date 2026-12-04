"""Adapter for open-source-parsers/jsoncpp (C++, CMake, jsontest).

The suite only runs in the verifier image (its toolchain differs from the
host's), so every test run, the agents' ./crucible-test included, is that
image running the task's own tests/test.sh. Hidden tests are fragments of
src/test_lib_json/main.cpp: test.sh appends `#include "<file>"` to a
pristine copy of it, so they use JSONTEST_FIXTURE_LOCAL and register with
its runner. Report ids are `<file stem>::<Fixture>/<test>`
(`main::ValueTest/memberCount`, `test_x_feature::ValueTest/test_r1_y`) and
`ctest::jsoncpp_readerwriter` for the two reader/writer data runs.
docs/adapters/jsoncpp.md says what each hook does and why.
"""

from __future__ import annotations

import re
import shlex
import subprocess
from collections.abc import Iterable
from pathlib import Path

from crucible.adapters import jsoncpp_lang as lang
from crucible.adapters.base import CodeMap, Mutant, Subsystem
from crucible.adapters.baseline_only import BaselineOnlyAdapter
from crucible.adapters.jsoncpp_codemap import SEED_IDEAS, SUBSYSTEMS, build_code_map
from crucible.gates._scoring import added_lines, source_files
from crucible.sandbox import image_tag

_PWD = "/@PWD@"  # stands for the directory test_command runs in

CANARY = """// Hidden feature tests.
#include "jsontest.h"
#include <json/json.h>
{tests}"""

CANARY_TEST = """
JSONTEST_FIXTURE_LOCAL(CharReaderTest, {name}) {{
  Json::CharReaderBuilder builder;
  builder["{word}"] = true;
  Json::Value invalid;
  JSONTEST_ASSERT(builder.validate(&invalid)) << invalid.toStyledString();
}}
"""


class JsoncppAdapter(BaselineOnlyAdapter):
    name = "jsoncpp"
    language = "cpp"
    runner_log = "tests.log"
    feature_test_glob = "test_*_feature.cpp"
    # As typed in the agent container; on the host agents use ./crucible-test.
    container_test_command = (
        "cmake --build build && ctest --test-dir build --output-on-failure"
    )
    forbidden_pattern = lang.FORBIDDEN_CALLS
    subsystems: list[Subsystem] = SUBSYSTEMS
    # Every gate scenario only starts after a rebuild; a quick pass would
    # build twice. `true` sends each mutant straight to the full verifier.
    quick_command = "true"

    def __init__(self) -> None:
        super().__init__()
        self._defined: dict[str, set[str]] = {}

    # --- running tests ------------------------------------------------------

    @property
    def test_sh(self) -> Path:
        return self.templates_dir / "tests" / "test.sh"

    def _docker(self, checkout: str) -> list[str]:
        return [
            "docker", "run", "--rm", "--network", "none", "--cpus", "2", "--memory", "2g",
            "-v", f"{checkout}:/agent:ro",
            "-v", f"{self.test_sh}:/crucible/test.sh:ro",
            "-e", "CRUCIBLE_AGENT_SRC=/agent",
        ]  # fmt: skip

    def host_test_argv(self, checkout: Path) -> list[str]:
        """The verifier image runs test.sh on this checkout's source and test
        files (read-only); the agent's arguments select tests."""
        return [
            *self._docker(str(checkout)),
            image_tag(self),
            "bash",
            "/crucible/test.sh",
        ]

    def host_env(self, checkout: Path) -> dict[str, str]:
        # Nothing runs on the host but docker; the checkout is mounted.
        return {}

    def test_command(self, junit_path: str) -> list[str]:
        """The whole suite on the checkout in the current directory, in the
        verifier image; JUnit at `junit_path` on the host."""
        report = Path(junit_path)
        words = [
            *self._docker(_PWD), "-v", f"{report.parent}:/out",
            "-e", f"CRUCIBLE_JUNIT_OUT=/out/{report.name}",
            image_tag(self), "bash", "/crucible/test.sh",
        ]  # fmt: skip
        script = " ".join(
            '"$PWD"' + shlex.quote(w[len(_PWD) :])
            if w.startswith(_PWD)
            else shlex.quote(w)
            for w in words
        )
        return ["sh", "-c", script]

    def quick_test_command(self, files: list[str]) -> str:
        return self.quick_command

    def normalize_test_id(self, test_id: str) -> str:
        """`ValueTest/x`, `main.cpp::ValueTest/x` or
        `src/test_lib_json/main.cpp::ValueTest/x` -> `main::ValueTest/x`;
        `jsoncpp_readerwriter` -> `ctest::jsoncpp_readerwriter`. Report ids
        come back unchanged."""
        t = test_id.strip()
        if "::" in t:
            file, _, name = t.partition("::")
            return f"{lang.stem(file)}::{name}"
        if t.startswith("jsoncpp_readerwriter"):
            return f"ctest::{t}"
        return f"main::{t}" if "/" in t else t

    # --- hidden tests and the canary -------------------------------------------

    def feature_test_name(self, slug: str) -> str:
        return f"test_{re.sub(r'[^a-z0-9]+', '_', slug.lower()).strip('_')}_feature.cpp"

    def render_canary(self, tests: list[tuple[str, str]]) -> str:
        """Each canary test enables a reader setting no solution adds (the
        word carries the nonce) and asserts the builder accepts it, the way a
        feature test of a new setting would; validate() rejects it."""
        return CANARY.format(
            tests="".join(CANARY_TEST.format(name=n, word=w) for n, w in tests)
        )

    def test_in_file(self, test_id: str, file_name: str) -> bool:
        return test_id.split("::", 1)[0] == lang.stem(file_name)

    def test_names(self, source: str) -> list[str]:
        return lang.test_names(source)

    def tagged_for(self, test_id: str, requirement: str) -> bool:
        name = test_id.split("::", 1)[-1].rsplit("/", 1)[-1]
        return name.startswith(f"test_{requirement.lower()}_")

    def names_used(self, source: str) -> set[str]:
        return lang.names_used(source)

    # --- knowledge of the source ---------------------------------------------

    def source_pathspecs(self) -> list[str]:
        return list(self.source_dirs)

    def novelty_pathspecs(self) -> list[str]:
        return [*self.source_dirs, "doc", "README.md", "example"]

    def code_map(self, checkout: Path) -> CodeMap:
        return build_code_map(checkout, self.subsystems)

    def seed_ideas(self) -> list[dict[str, str]]:
        return [dict(i) for i in SEED_IDEAS]

    def _show(self, ref: str, path: str) -> str:
        r = subprocess.run(
            ["git", "-C", str(self.clone), "show", f"{ref}:{path}"],
            capture_output=True,
            text=True,
        )
        return r.stdout if r.returncode == 0 else ""

    def defined_names(self, ref: str) -> set[str]:
        if ref not in self._defined:
            files = source_files(self, ref)
            texts = [self._show(ref, f) for f in files]
            self._defined[ref] = lang.defined_names(texts) | {
                n
                for f, text in zip(files, texts, strict=True)
                if f.endswith(".h")
                for n in lang.declared_names(text)
            }
        return set(self._defined[ref])

    def changed_symbols(self, patch: str) -> set[str]:
        """`<file>::<definition>` for each added line: a function's qualified
        name (`Value::isMember`), `Class::member` for a line in a class body,
        or the name a namespace-level line declares."""
        out: set[str] = set()
        for path, (new, hunks) in lang.split_patch(patch).items():
            text = lang.apply_file(
                "" if new else self._show(self.base_commit, path), hunks
            )
            scopes = lang.line_scopes(text)
            code = lang.mask(text).split("\n")
            added = sorted({no for p, no, _ in added_lines(patch) if p == path})
            for no in added:
                if no - 1 < len(code) and code[no - 1].strip():
                    sym = lang.symbol_at(scopes[no - 1], code[no - 1])
                    if sym:
                        out.add(f"{path}::{sym}")
        return out

    def foreign_imports(self, line: str) -> list[str]:
        return lang.foreign_includes(line)

    def private_names(self, line: str) -> list[str]:
        return lang.private_names(line)

    def novelty_probes(self, names: list[str]) -> list[str]:
        return [p for n in names if (p := lang.novelty_probe(n))]

    def mutate(
        self, patched: Path, patch: str, max_mutants: int, seed: int
    ) -> Iterable[Mutant]:
        from crucible.adapters.jsoncpp_mutate import mutants_for_patch

        return mutants_for_patch(self, patched, patch, max_mutants, seed)

    def tamper_probes(self, scratch: Path) -> dict[str, dict]:
        from crucible.adapters.jsoncpp_probes import make_probes

        return make_probes(self, scratch)
