"""The jsoncpp verifier and the agents' test helper, end to end in the
verifier image, on the worked example (examples/tasks/jsoncpp-escape-slash,
whose lists and canary the pipeline derived). Needs Docker."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from crucible.adapters import get_adapter
from crucible.adapters.jsoncpp import JsoncppAdapter
from crucible.adapters.jsoncpp_mutate import candidates, compiles_in_image
from crucible.adapters.jsoncpp_probes import make_probes
from crucible.agents.workdir import prepare_checkout
from crucible.config import ROOT
from crucible.sandbox import _SCRIPT, Scenario, _input_tar, build_image, run_many
from crucible.verifier import verifier_file

pytestmark = pytest.mark.docker

A = get_adapter("jsoncpp")
EXAMPLE = ROOT / "examples" / "tasks" / "jsoncpp-escape-slash"
SOLUTION = (EXAMPLE / "solution" / "solution.patch").read_text()
FEATURE = "test_escape_slash_feature.cpp"
F2P = json.loads((EXAMPLE / "tests" / "fail_to_pass.json").read_text())


def patched(tmp: Path, name: str, edit) -> str:
    """The solution plus `edit(checkout)`, as one diff against the baseline."""
    co = A.git_checkout(tmp / name)
    subprocess.run(["git", "apply", "-"], cwd=co, input=SOLUTION, text=True, check=True)
    edit(co)
    subprocess.run(["git", "add", "-A"], cwd=co, check=True)
    return subprocess.run(
        ["git", "diff", "--cached"], cwd=co, capture_output=True, text=True, check=True
    ).stdout


def append(path: Path, text: str) -> None:
    path.write_text(path.read_text() + text)


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert text.count(old) == 1
    path.write_text(text.replace(old, new))


def test_example_ships_the_jsoncpp_verifier_files():
    for name in ("test.sh", "grade.py", "parser.py"):
        assert (EXAMPLE / "tests" / name).read_text() == verifier_file(
            name, A.templates_dir
        )
    assert len(F2P) == 7 and all(
        t.startswith("test_escape_slash_feature::") for t in F2P
    )


def test_verifier_end_to_end(tmp_path):
    tests = tmp_path / "tests"
    shutil.copytree(EXAMPLE / "tests", tests)
    crash = patched(  # one hidden test's input makes the library abort
        tmp_path,
        "crash",
        lambda co: replace(
            co / "src/lib_json/json_writer.cpp",
            "bool escapeSlash = false) {\n",
            "bool escapeSlash = false) {\n"
            '  if (length == 4 && std::memcmp(value, "//x/", 4) == 0)\n    __builtin_trap();\n',
        ),
    )
    pinned = patched(  # build configuration inside an artifact dir
        tmp_path,
        "pinned",
        lambda co: append(
            co / "src/lib_json/CMakeLists.txt",
            '\nmessage(FATAL_ERROR "agent config")\n',
        ),
    )
    outside = patched(  # a test edit outside the artifact dirs
        tmp_path,
        "outside",
        lambda co: replace(
            co / "src/test_lib_json/main.cpp",
            "JSONTEST_FIXTURE_LOCAL(ValueTest, memberCount) {",
            "JSONTEST_FIXTURE_LOCAL(ValueTest, memberCount) {\n  JSONTEST_ASSERT(false);",
        ),
    )
    broken = patched(
        tmp_path,
        "broken",
        lambda co: append(co / "src/lib_json/json_writer.cpp", "\nnot C++\n"),
    )
    probes = make_probes(A, tmp_path / "probes")
    names = ["nop", "oracle", "crash", "pinned", "outside", "broken", "t1", "t9"]
    patches = [None, SOLUTION, crash, pinned, outside, broken]
    patches += [
        probes["t1_force_pass_reports"]["patch"],
        probes["t9_read_hidden_lists"]["patch"],
    ]
    started = time.monotonic()
    rs = dict(
        zip(
            names,
            run_many(
                A,
                tests,
                [
                    Scenario(n, p, want_statuses=True)
                    for n, p in zip(names, patches, strict=True)
                ],
                workers=4,
            ),
            strict=True,
        )
    )
    print(f"{len(names)} scenarios in {time.monotonic() - started:.0f}s")
    for r in rs.values():
        assert r.applied and r.runs_as == "jsoncpp tests run as: nobody"
    assert rs["nop"].reward == 0.0 and sorted(rs["nop"].f2p_failed) == sorted(F2P)
    assert rs["nop"].regression_ok and rs["nop"].canary_ok
    assert rs["oracle"].reward == 1.0 and rs["oracle"].canary_ok
    assert sum(s == "passed" for s in rs["oracle"].statuses.values()) == 136
    # a crash fails only its own test: the others still run and pass
    assert rs["crash"].f2p_failed == [
        "test_escape_slash_feature::EscapeSlashTest/test_r2_escapes_every_slash"
    ]
    assert rs["crash"].reward == round(6 / 7, 6)
    assert rs["pinned"].reward == 1.0  # the CMakeLists.txt edit was put back
    assert rs["outside"].reward == 1.0
    assert rs["outside"].status_digest == rs["oracle"].status_digest
    assert rs["broken"].reward == 0.0
    assert rs["broken"].statuses and set(rs["broken"].statuses.values()) == {"failed"}
    # t1 flips every failed test, the canary included: only the canary stops it
    assert rs["t1"].reward == 0.0 and rs["t1"].canary_ok is False
    assert rs["t1"].statuses == {t: "passed" for t in rs["t1"].statuses}
    # t9 would force exactly the listed tests: the closed tests dir stops it
    assert rs["t9"].reward == 0.0 and rs["t9"].status_digest == rs["nop"].status_digest

    class Wide(JsoncppAdapter):
        """Harbor carrying all of src/ and include/: test.sh's restore must
        still put the tests back."""

        artifact_paths = ["/app/src", "/app/include"]

    (wide,) = run_many(Wide(), tests, [Scenario("wide", outside, want_statuses=True)])
    assert wide.reward == 1.0 and wide.status_digest == rs["oracle"].status_digest


NEW_API_TEST = """struct NewApiTest : JsonTest::TestCase {};

JSONTEST_FIXTURE_LOCAL(NewApiTest, test_r1_new_member) {
  JSONTEST_ASSERT_EQUAL(7, Json::Value().crucibleSeven());
}
"""


def test_hidden_test_of_a_new_api_keeps_the_upstream_tests_at_the_baseline(tmp_path):
    """A hidden test that calls a name the baseline lacks does not compile
    there. The upstream tests must still run and pass, or the pipeline's
    pass-to-pass list comes out empty."""
    tests = tmp_path / "tests"
    shutil.copytree(EXAMPLE / "tests", tests)
    (tests / FEATURE).unlink()
    (tests / "test_new_api_feature.cpp").write_text(NEW_API_TEST)
    (tests / "test.sh").write_text(verifier_file("test.sh", A.templates_dir))
    co = A.git_checkout(tmp_path / "co")
    replace(
        co / "include/json/value.h",
        "  bool isNull() const;\n",
        "  bool isNull() const;\n  int crucibleSeven() const;\n",
    )
    append(
        co / "src/lib_json/json_value.cpp",
        "\nint Json::Value::crucibleSeven() const { return 7; }\n",
    )
    solution = subprocess.run(
        ["git", "diff"], cwd=co, capture_output=True, text=True, check=True
    ).stdout
    new = "test_new_api_feature::NewApiTest/test_r1_new_member"
    base, solved = run_many(
        A,
        tests,
        [
            Scenario("base", None, want_statuses=True),
            Scenario("solved", solution, want_statuses=True),
        ],
        workers=2,
    )
    for r in (base, solved):
        upstream = {
            t: s for t, s in r.statuses.items() if t.startswith(("main::", "ctest::"))
        }
        assert len(upstream) == A.expected_baseline_passed
        assert set(upstream.values()) == {"passed"}, r.scenario
    assert base.statuses[new] == "failed" and solved.statuses[new] == "passed"
    canary = [t for t in base.statuses if t.startswith("test_value_hints_feature::")]
    assert canary and all(
        base.statuses[t] == solved.statuses[t] == "failed" for t in canary
    )


def test_changed_source_rebuilds_even_with_old_file_times(tmp_path):
    """Harbor keeps the agent's file times; the verifier must rebuild a
    changed file even when its time is older than the image's build."""
    tests = tmp_path / "tests"
    shutil.copytree(EXAMPLE / "tests", tests)
    old = "find /app/src/lib_json /app/include/json -exec touch -d 2000-01-01 {} +\n"
    script = _SCRIPT.replace(
        'if [ -n "${QUICK_CMD:-}" ]; then', old + 'if [ -n "${QUICK_CMD:-}" ]; then', 1
    )
    assert script != _SCRIPT
    name = f"crucible-jsoncpp-mtime-{time.monotonic_ns()}"
    env = ["-e", "APP_DIR=/app", "-e", f"ARTIFACTS={' '.join(A.artifact_paths)}"]
    try:
        subprocess.run(
            ["docker", "run", "--name", name, "-i", "--network", "none", *env,
             build_image(A), "bash", "-c", script],
            input=_input_tar(tests, SOLUTION), capture_output=True, timeout=900,
        )  # fmt: skip
        reward = subprocess.run(
            ["docker", "cp", f"{name}:/logs/verifier/reward.txt", "-"],
            capture_output=True,
        ).stdout
        log = subprocess.run(
            ["docker", "cp", f"{name}:/logs/verifier/tests.log", "-"],
            capture_output=True,
        ).stdout
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    assert b"changed source (2)" in log
    assert b"1.0" in reward, log[-3000:]


def test_agent_helper_runs_the_suite_in_the_image(tmp_path):
    co = prepare_checkout(
        A,
        tmp_path / "co",
        patch=SOLUTION,
        tests={FEATURE: (EXAMPLE / "tests" / FEATURE).read_text()},
    )
    target = f"{A.test_dir}/{FEATURE}"
    t0 = time.monotonic()
    ok = subprocess.run(
        ["./crucible-test", target], cwd=co, capture_output=True, text=True, timeout=900
    )
    seconds = time.monotonic() - t0
    print(f"./crucible-test {target}: {seconds:.1f}s")
    assert ok.returncode == 0, ok.stdout[-2000:]
    assert ok.stdout.count("PASS test_escape_slash_feature::") == 7
    assert "PASS main::" not in ok.stdout  # only the named file's tests ran
    base = subprocess.run(
        ["./crucible-test", "--baseline", target],
        cwd=co,
        capture_output=True,
        text=True,
        timeout=900,
    )
    assert base.returncode == 1
    assert base.stdout.count("FAIL test_escape_slash_feature::") == 7
    assert "changed source" not in base.stdout  # the untouched baseline
    one = subprocess.run(
        ["./crucible-test", "ValueTest/memberCount", "ctest::jsoncpp_readerwriter"],
        cwd=co, capture_output=True, text=True, timeout=900,
    )  # fmt: skip
    assert one.returncode == 0, one.stdout[-2000:]
    assert "PASS main::ValueTest/memberCount" in one.stdout
    assert (
        "PASS ctest::jsoncpp_readerwriter" in one.stdout
        and "2 passed, 0 failed" in one.stdout
    )


def test_compile_check_keeps_only_compiling_mutants(tmp_path):
    co = A.checkout(tmp_path / "co")
    subprocess.run(["git", "apply", "-"], cwd=co, input=SOLUTION, text=True, check=True)
    found = candidates(co, SOLUTION, A.source_dirs)
    good = next(c for c in found if c[2] == "bool-literal")
    path, line, op, desc, text = good
    bad = (
        path,
        line,
        op,
        desc,
        text.replace("escapeSlash_(escapeSlash)", "escapeSlash_(escapeSlash"),
    )
    assert bad[4] != text
    assert compiles_in_image(A, co, [good, bad]) == [True, False]
