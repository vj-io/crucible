"""The zod and jsoncpp adapters: baseline-stage wiring, no Docker needed."""

from __future__ import annotations

import re

import pytest

from crucible.adapters import get_adapter
from crucible.adapters.baseline_only import BaselineOnlyAdapter
from crucible.config import TEMPLATES
from crucible.sandbox import image_tag, render_verifier_dockerfile
from crucible.verifier import assemble_tests_dir, verifier_file

NAMES = ["zod", "jsoncpp"]

# Shapes of the real reports: vitest's reporter and `ctest --output-junit`.
VITEST_XML = """<testsuites><testsuite name="a.test.ts"><testcase classname="packages/zod/src/a.test.ts" name="parses > ok"/>
<testcase classname="packages/zod/src/a.test.ts" name="parses > bad"><failure message="x"/></testcase></testsuite></testsuites>"""
CTEST_XML = """<testsuite name="(empty)"><testcase name="jsoncpp_readerwriter" classname="jsoncpp_readerwriter"/>
<testcase name="jsoncpp_test" classname="jsoncpp_test"><failure message="x"/></testcase></testsuite>"""


@pytest.mark.parametrize("name", NAMES)
def test_pinned_and_one_commit_fetch(name):
    a = get_adapter(name)
    assert re.fullmatch(r"[0-9a-f]{40}", a.base_commit)
    assert "@sha256:" in a.base_image
    df = render_verifier_dockerfile(a)
    assert df.count("git fetch") == 1 and f"--depth 1 origin {a.base_commit}" in df
    assert "COPY" not in df  # the sandbox passes tests on stdin
    assert image_tag(a) == f"crucible-{name}-verifier:{a.base_commit[:12]}"
    assert a.templates_dir == TEMPLATES.parent / "templates" / name


@pytest.mark.parametrize(
    "name,xml,ok",
    [
        ("zod", VITEST_XML, "packages/zod/src/a.test.ts::parses > ok"),
        ("jsoncpp", CTEST_XML, "jsoncpp_readerwriter::jsoncpp_readerwriter"),
    ],
)
def test_parse_results_pass_and_fail(name, xml, ok, tmp_path):
    f = tmp_path / "j.xml"
    f.write_text(xml)
    r = get_adapter(name).parse_results(str(f))
    assert r[ok] == "passed"  # positive control
    assert "failed" in r.values()  # the same report must also show a failure


@pytest.mark.parametrize("name", NAMES)
def test_test_command_writes_junit(name):
    assert any("/j.xml" in w for w in get_adapter(name).test_command("/j.xml"))


@pytest.mark.parametrize("name", NAMES)
def test_own_test_sh_shared_grader(name, tmp_path):
    a = get_adapter(name)
    own = verifier_file("test.sh", a.templates_dir)
    assert own != verifier_file("test.sh")  # the repository's runner
    assert "runuser -u nobody" in own and "reward.txt" in own
    assert verifier_file("grade.py", a.templates_dir) == verifier_file("grade.py")

    class Canaried(type(a)):
        """The two canary hooks a full adapter adds; nothing else."""

        def feature_test_name(self, slug: str) -> str:
            return f"{slug}.test"

        def render_canary(self, tests: list[tuple[str, str]]) -> str:
            return "canary\n"

    d = assemble_tests_dir(Canaried(), tmp_path / "t", {}, "abc123")
    assert (d / "test.sh").read_text() == own
    assert (d / "test.sh").stat().st_mode & 0o111
    assert b"\r" not in (d / "test.sh").read_bytes()


def test_click_keeps_shared_runner(tmp_path):
    d = assemble_tests_dir(get_adapter("click"), tmp_path / "t", {}, "abc123")
    assert (d / "test.sh").read_text() == (TEMPLATES / "tests" / "test.sh").read_text()


@pytest.mark.parametrize(
    "name",
    # A branch that fills an adapter in drops it from here, not from the file.
    # A full adapter may still derive from BaselineOnlyAdapter for its
    # baseline-stage members, so the test is whether code_map is still the stub.
    [n for n in NAMES if type(get_adapter(n)).code_map is BaselineOnlyAdapter.code_map],
)
def test_generation_methods_say_baseline_only(name, tmp_path):
    a = get_adapter(name)
    with pytest.raises(NotImplementedError, match="baseline stage only"):
        a.code_map(tmp_path)
    with pytest.raises(NotImplementedError, match="baseline stage only"):
        a.novelty_probes(["x"])
