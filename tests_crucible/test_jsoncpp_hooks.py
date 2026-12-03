"""The jsoncpp adapter's hooks, without Docker: naming, ids, the canary,
C++ text knowledge, the code map and seed ideas, and the verifier harness's
pure functions (extracted from the shipped test.sh and run here)."""

from __future__ import annotations

import inspect
import json
import re
import subprocess
from fnmatch import fnmatch
from pathlib import Path

import pytest

from crucible.adapters import get_adapter
from crucible.adapters import jsoncpp_lang as lang
from crucible.adapters.base import RepoAdapter
from crucible.adapters.jsoncpp_codemap import SEED_IDEAS, SUBSYSTEMS
from crucible.agents.workdir import _test_helper
from crucible.config import ROOT, load_config
from crucible.gates import scope
from crucible.gates._scoring import ere, git_grep, source_files
from crucible.stages.plan import plan
from crucible.verifier import (
    CANARY_FILES,
    VERIFIER_FILES,
    canary_file_name,
    canary_tests,
    parse_junit,
)

A = get_adapter("jsoncpp")
EXAMPLE = ROOT / "examples" / "tasks" / "jsoncpp-escape-slash"
PATCH = (EXAMPLE / "solution" / "solution.patch").read_text()
TEST_SH = A.templates_dir / "tests" / "test.sh"


def harness() -> dict:
    """The Python harness embedded in the shipped test.sh, loaded as a module."""
    text = TEST_SH.read_text()
    src = text.split("<<'HARNESS'\n", 1)[1].split("\nHARNESS\n", 1)[0]
    ns: dict = {"__name__": "harness"}
    exec(compile(src, "test.sh:HARNESS", "exec"), ns)
    return ns


H = harness()


def show(path: str) -> str:
    return subprocess.run(
        ["git", "-C", str(A.clone), "show", f"{A.base_commit}:{path}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


# ------------------------------------------------------- protocol and facts


def test_every_hook_is_implemented_with_the_protocol_signature():
    members = set(RepoAdapter.__annotations__) | {
        n for n, v in vars(RepoAdapter).items() if callable(v) and n[0] != "_"
    }
    assert len(members) >= 40
    for m in sorted(members):
        attr = getattr(A, m)  # must not raise NotImplementedError
        if callable(attr) and callable(getattr(RepoAdapter, m, None)):
            want = list(inspect.signature(getattr(RepoAdapter, m)).parameters)
            assert list(inspect.signature(getattr(type(A), m)).parameters) == want, m


def test_artifacts_carry_source_only():
    """Every source dir crosses to the verifier; no test or build file does,
    except src/lib_json/CMakeLists.txt, which test.sh pins."""
    arts = [p.removeprefix(A.app_dir + "/") for p in A.artifact_paths]
    assert sorted(arts) == sorted(A.source_dirs) == ["include/json", "src/lib_json"]
    for d in A.source_dirs:
        assert source_files(A, A.base_commit) and any(
            f.startswith(d + "/") for f in source_files(A, A.base_commit)
        )
    files = subprocess.run(
        ["git", "-C", str(A.clone), "ls-tree", "-r", "--name-only", A.base_commit],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    crossing = [f for f in files if any(f.startswith(a + "/") for a in arts)]
    assert len(crossing) >= 15  # positive control: the source is there
    non_source = [f for f in crossing if not f.endswith((".h", ".cpp", ".inl"))]
    assert non_source == list(H["PINNED"]) == ["src/lib_json/CMakeLists.txt"]
    assert not any(f.startswith(A.test_dir + "/") for f in crossing)
    assert tuple(A.source_dirs) == H["EDITABLE"]


def test_config_block_values_exist_at_the_pin():
    rc = load_config().repo_config("jsoncpp")
    assert rc.test_dir == "src/test_lib_json" and show(f"{rc.test_dir}/main.cpp")
    assert (
        "-DJSONCPP_WITH_POST_BUILD_UNITTEST=OFF" in rc.install
    )  # no test run at build
    assert rc.expected_baseline_passed == 129


# ---------------------------------------------- hidden tests, ids and canary


def test_feature_files_and_canary_match_the_glob_and_nothing_else():
    names = [A.feature_test_name("Escape slash"), canary_file_name(A, "abc123")]
    assert names[0] == "test_escape_slash_feature.cpp"
    assert all(fnmatch(n, A.feature_test_glob) for n in names)
    assert all(H["HIDDEN"].fullmatch(n) for n in names)
    for other in [*VERIFIER_FILES, "canary.json", "fail_to_pass.json", "Dockerfile",
                  "main.cpp", "jsontest.cpp", "test_x_feature.py"]:  # fmt: skip
        assert not fnmatch(other, A.feature_test_glob), other
    assert A.feature_test_name("a-b") != A.feature_test_name("a-c")
    assert {canary_file_name(A, f"n{i}") for i in range(40)} <= {
        A.feature_test_name(f) for f in CANARY_FILES
    }


def test_canary_is_one_failing_feature_like_test_per_name():
    tests = canary_tests("abc123")
    src = A.render_canary(tests)
    assert A.test_names(src) == [n for n, _ in tests]
    for name, word in tests:
        assert re.match(r"test_r\d_[a-z]+_[a-z]+$", name)
        assert f'builder["{word}"] = true;' in src and "abc123" in word
    assert "JSONTEST_ASSERT(builder.validate(&invalid))" in src
    # the word is a setting jsoncpp rejects: not among the keys it validates
    assert word not in show("src/lib_json/json_reader.cpp")


def test_ids_name_their_file_and_requirement():
    f = "test_x_feature.cpp"
    assert A.test_in_file("test_x_feature::FooTest/test_r1_a", f)
    assert not A.test_in_file("test_x_featurex::FooTest/test_r1_a", f)
    assert not A.test_in_file("main::FooTest/test_x_feature", f)
    assert not A.test_in_file("ctest::jsoncpp_readerwriter", f)
    assert A.tagged_for("test_x_feature::FooTest/test_r5_bounds", "R5")
    assert not A.tagged_for("test_x_feature::FooTest/test_r50_bounds", "R5")
    assert not A.tagged_for("test_x_feature::test_r5_x/other", "R5")


@pytest.mark.parametrize(
    "given,want",
    [
        ("main::ValueTest/memberCount", "main::ValueTest/memberCount"),
        ("ValueTest/memberCount", "main::ValueTest/memberCount"),
        ("src/test_lib_json/main.cpp::ValueTest/x", "main::ValueTest/x"),
        ("jsoncpp_readerwriter", "ctest::jsoncpp_readerwriter"),
        ("ctest::jsoncpp_readerwriter", "ctest::jsoncpp_readerwriter"),
    ],
)
def test_normalize_test_id(given, want):
    assert A.normalize_test_id(given) == want


def test_test_names_skip_comments_strings_and_the_macro_definition():
    src = (
        "// JSONTEST_FIXTURE_LOCAL(A, test_r9_commented)\n"
        "#define JSONTEST_FIXTURE_LOCAL(F, n) X\n"
        'const char* s = "JSONTEST_FIXTURE_LOCAL(A, test_r9_string)";\n'
        "/* JSONTEST_FIXTURE_LOCAL(A, test_r9_block) */\n"
        "JSONTEST_FIXTURE_LOCAL(EscapeTest, test_r1_real) {}\n"
        "JSONTEST_FIXTURE_LOCAL( EscapeTest , test_r2_spaced ) {}\n"
    )
    assert A.test_names(src) == ["test_r1_real", "test_r2_spaced"]
    assert H["tests_in"](src) == [
        "EscapeTest/test_r1_real",
        "EscapeTest/test_r2_spaced",
    ]
    main = show("src/test_lib_json/main.cpp")
    assert len(H["tests_in"](main)) == 128  # 127 built here + one _WIN32 test


# ------------------------------------------------------ the verifier harness


def test_harness_shares_the_adapters_cpp_expressions():
    assert H["CODE"].pattern == lang.CODE.pattern
    assert H["FIXTURE"].pattern == lang.FIXTURE.pattern


@pytest.mark.parametrize(
    "rc,out,ok",
    [
        (0, "Testing A/b: OK\n", True),
        (0, "Testing A/b: some output OK\n", True),
        (1, "Testing A/b: OK\n", False),  # exit status decides too
        (None, "Testing A/b: OK\n", False),  # timed out
        (0, "Testing A/b: FAILED\n* Detail\nOK\n", False),
        (0, "Testing A/b: OK\nTesting A/b: FAILED\n", False),
        (0, "", False),  # crashed before the runner spoke
        (0, "Testing A/bc: OK\n", False),  # another test's line
    ],
)
def test_harness_verdict(rc, out, ok):
    assert H["verdict"]("A/b", rc, out) is ok


def test_harness_junit_is_what_the_shipped_parser_reads(tmp_path):
    rows = [
        ("main", "ValueTest/memberCount", True, "", 0.01),
        (
            "test_x_feature",
            "XTest/test_r1_a",
            False,
            "exit code 1\n\x00\x1b[31mbad\n",
            0.2,
        ),
        ("ctest", "jsoncpp_readerwriter", False, "", 0.0),
    ]
    f = tmp_path / "junit.xml"
    f.write_text(H["junit"](rows))
    assert parse_junit(f) == {
        "main::ValueTest/memberCount": "passed",
        "test_x_feature::XTest/test_r1_a": "failed",
        "ctest::jsoncpp_readerwriter": "failed",
    }
    assert A.parse_results(str(f)) == parse_junit(f)


def test_task_toml_carries_the_source_dirs_only():
    import tomllib

    from crucible.models import Candidate, Slot
    from crucible.stages.package import render_task_toml

    slot = Slot(
        id="s1",
        subsystem="comments",
        change_kind="extension",
        depth="isolated",
        size="small",
    )
    text = render_task_toml(A, Candidate(id="jsoncpp-x", slot=slot))
    toml = tomllib.loads(text)
    assert toml["artifacts"] == ["/app/src/lib_json", "/app/include/json"]
    assert (
        toml["metadata"]["language"] == "cpp"
        and toml["metadata"]["base_commit"] == A.base_commit
    )
    assert "conftest" not in text and "src/lib_json" in text


def test_test_sh_keeps_the_verifier_duties():
    sh = TEST_SH.read_text()
    assert sh.index('echo "0.0" > "$LOG_DIR/reward.txt"') < sh.index("<<'HARNESS'")
    assert sh.index('chmod 700 "$TESTS_DIR"') < sh.index(
        "<<'HARNESS'"
    )  # before the build
    assert 'echo "jsoncpp tests run as: nobody"' in sh and A.runner_log == "tests.log"
    assert '"$PYTHON" "$TESTS_DIR/grade.py"' in sh and sh.rstrip().endswith("exit 0")
    assert b"\r" not in TEST_SH.read_bytes()


# ----------------------------------------------------- agents and the host


def test_host_helper_runs_test_sh_in_the_verifier_image(tmp_path):
    argv = A.host_test_argv(Path("/@CHECKOUT@"))
    assert argv[:2] == ["docker", "run"] and "--network" in argv
    assert argv[argv.index("--network") + 1] == "none"
    assert "/@CHECKOUT@:/agent:ro" in argv and "CRUCIBLE_AGENT_SRC=/agent" in argv
    assert f"{TEST_SH}:/crucible/test.sh:ro" in argv
    assert argv[-3:] == [
        f"crucible-jsoncpp-verifier:{A.base_commit[:12]}",
        "bash",
        "/crucible/test.sh",
    ]
    script = _test_helper(A)
    assert """-v ''"$ROOT":/agent:ro""" in script
    helper = tmp_path / "crucible-test"
    helper.write_text(script)
    assert subprocess.run(["sh", "-n", str(helper)]).returncode == 0
    assert A.host_env(Path("/x")) == {}
    assert A.quick_test_command(["a.cpp"]) == "true"


def test_test_command_writes_the_report_where_asked(tmp_path):
    argv = A.test_command("/r e/j.xml")
    assert argv[:2] == ["sh", "-c"]
    assert "-v '/r e:/out'" in argv[2] and "CRUCIBLE_JUNIT_OUT=/out/j.xml" in argv[2]
    assert '-v "$PWD":/agent:ro' in argv[2]
    assert subprocess.run(["sh", "-n", "-c", argv[2]]).returncode == 0


# -------------------------------------------------- knowledge of the source


def test_names_used_by_a_test():
    src = (
        "// Json::Commented\n"
        'const char* s = "Json::InString";\n'
        "Json::Value v; Json::Value::Members m = v.getMemberNames();\n"
        "Json::StreamWriterBuilder b; b.newFeature(1); s.c_str(); p->size();\n"
    )
    assert A.names_used(src) == {
        "Value",
        "Members",
        "getMemberNames",
        "StreamWriterBuilder",
        "newFeature",
    }


def test_defined_names_at_the_baseline():
    names = A.defined_names(A.base_commit)
    for n in ("Value", "isMember", "nullValue", "CharReaderBuilder", "collectComments",
              "emitUTF8", "c_str", "JSON_ASSERT", "PrecisionType",
              # static constants and references: no `(` after the name
              "maxInt", "maxUInt", "maxInt64", "maxUInt64", "maxUInt64AsDouble",
              "maxLargestInt", "maxLargestUInt", "minInt", "minInt64",
              "minLargestInt", "null", "nullRef", "defaultRealPrecision"):  # fmt: skip
        assert n in names, n
    # Near misses: header data members, inline-code locals and plain words
    # stay out, or a test could name them without the instruction doing so.
    for n in ("value_", "comments_", "a1", "a5", "found", "current", "lc",
              "precision", "indentation", "string", "int64_t"):  # fmt: skip
        assert n not in names, n
    for n in ("escapeSlash", "resolvePointer", "if", "return"):
        assert n not in names, n
    assert len(names) > 300


def test_g10_takes_header_constants_as_existing_names():
    """G10 asks the instruction to mention only names the baseline lacks."""
    test = (
        "JSONTEST_FIXTURE_LOCAL(T, test_r1_x) {\n"
        "  JSONTEST_ASSERT_EQUAL(Json::Value::maxUInt,\n"
        '                        Json::Value().resolvePointer("")->asUInt());\n'
        "}\n"
    )
    used = A.names_used(test)
    assert {"maxUInt", "resolvePointer", "asUInt"} <= used
    assert used - A.defined_names(A.base_commit) == {"resolvePointer"}


def test_changed_symbols_of_the_worked_example():
    got = A.changed_symbols(PATCH)
    cpp = "src/lib_json/json_writer.cpp::"
    want = {
        cpp + "valueToQuotedStringN",
        cpp + "BuiltStyledStreamWriter::BuiltStyledStreamWriter",
        cpp + "BuiltStyledStreamWriter::escapeSlash_",
        cpp + "BuiltStyledStreamWriter::writeValue",
        cpp + "StreamWriterBuilder::newStreamWriter",
        cpp + "StreamWriterBuilder::validate",
        cpp + "StreamWriterBuilder::setDefaults",
    }
    assert want <= got
    assert all(
        s.startswith(("src/lib_json/json_writer.cpp::", "include/json/writer.h::"))
        for s in got
    )
    assert not any('escapeSlash"' in s or s.endswith("::") for s in got)


def test_apply_file_matches_git_apply(tmp_path):
    co = A.checkout(tmp_path / "co")
    subprocess.run(["git", "apply", "-"], cwd=co, input=PATCH, text=True, check=True)
    files = lang.split_patch(PATCH)
    assert sorted(files) == ["include/json/writer.h", "src/lib_json/json_writer.cpp"]
    for path, (new, hunks) in files.items():
        assert not new
        assert lang.apply_file(show(path), hunks) == (co / path).read_text()


def test_scopes_balance_in_every_source_file():
    for f in source_files(A, A.base_commit):
        scopes = lang.line_scopes(show(f))
        assert scopes[-1] == [], f  # every brace closed by the end of the file


def test_foreign_private_and_forbidden():
    assert A.foreign_imports("#include <boost/optional.hpp>") == ["boost/optional.hpp"]
    for ok in (
        "#include <string>",
        "#include <json/value.h>",
        '#include "json_tool.h"',
        "int x;",
    ):
        assert A.foreign_imports(ok) == [], ok
    assert A.private_names("static bool isHex(char c) {") == ["isHex"]
    assert A.private_names("  bool escapeSlash_ : 1;") == ["escapeSlash_"]  # bit-field
    assert A.private_names("  bool allowHex_ = false;") == ["allowHex_"]
    assert A.private_names("bool Value::isNull() const {") == []
    rx = scope.forbidden(A)
    for bad in (
        "std::system(cmd);",
        "FILE* p = popen(c, r);",
        "#include <sys/socket.h>",
        "int s = socket(1, 2, 3);",
    ):
        assert rx.search(bad), bad
    for good in ("value.isSystem();", "return connectors_;", '#include "json_tool.h"'):
        assert not rx.search(good), good


def test_novelty_probes_find_names_in_the_clone():
    probes = A.novelty_probes(["emitUTF8", "Value::isMember", "abc", "escapeSlash"])
    assert len(probes) == 3  # "abc" is too short to search
    hits = [git_grep(A, A.base_commit, ere(p), A.novelty_pathspecs()) for p in probes]
    assert hits[0] and hits[1] and not hits[2]


# ---------------------------------------------------- code map and planning


def test_code_map_lists_public_names_and_their_tests(tmp_path):
    cmap = A.code_map(A.checkout(tmp_path / "co"))
    value = cmap.modules["include/json/value.h"]
    assert {"Value", "ValueType", "Path", "PathArgument"} <= set(value)
    assert {"CharReaderBuilder", "parseFromStream"} <= set(
        cmap.modules["include/json/reader.h"]
    )
    assert "src/test_lib_json/main.cpp" in cmap.tests_for["include/json/value.h"]
    assert "Value" in cmap.to_prompt("value-model")


def test_subsystems_name_real_files():
    assert 6 <= len(SUBSYSTEMS) <= 8 and len({s.key for s in SUBSYSTEMS}) == len(
        SUBSYSTEMS
    )
    files = set(source_files(A, A.base_commit))
    for s in SUBSYSTEMS:
        assert s.paths and set(s.paths) <= files, s.key


def test_seed_ideas_cover_the_plan_and_are_new():
    kinds = {i["change_kind"] for i in SEED_IDEAS}
    assert len(SEED_IDEAS) >= 6 and kinds == {
        "new-public-api",
        "extension",
        "behaviour-change",
    }
    assert sum(i["depth"] in ("paired", "cross-cutting") for i in SEED_IDEAS) >= 3
    assert {i["subsystem"] for i in SEED_IDEAS} == {s.key for s in SUBSYSTEMS}
    # the names the ideas introduce do not exist at the pin (upstream HEAD
    # 93acc7b was checked the same way when they were written)
    new_names = {
        "json-pointer": ["resolvePointer"],
        "visit": ["visit"],
        "allowHexNumbers": ["allowHexNumbers"],
        "maxInlineWidth": ["maxInlineWidth"],
        "parseQuotedString": ["parseQuotedString"],
        "clearComments": ["clearComments"],
    }
    assert set(new_names) <= {i["name"] for i in SEED_IDEAS}
    control = A.novelty_probes(["emitUTF8"])[0]
    assert git_grep(A, A.base_commit, ere(control), A.novelty_pathspecs())
    for idea, names in new_names.items():
        text = next(i["text"] for i in SEED_IDEAS if i["name"] == idea)
        for name in names:
            assert name in text
            hits = git_grep(
                A,
                A.base_commit,
                ere(A.novelty_probes([name])[0]),
                A.novelty_pathspecs(),
            )
            assert not hits, (idea, name, hits[:2])


def test_plan_is_valid_and_deterministic(tmp_path):
    from crucible.config import Dirs

    cfg = load_config()
    a = plan(A, cfg, cfg.plan_count, Dirs(out=tmp_path / "a"))
    b = plan(A, cfg, cfg.plan_count, Dirs(out=tmp_path / "b"))
    assert [s.model_dump() for s in a] == [s.model_dump() for s in b]
    report = json.loads((tmp_path / "a" / "work" / "plan.json").read_text())
    assert report["plan_check"]["passed"], report["plan_check"]
