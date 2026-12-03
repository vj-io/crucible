"""The zod adapter's hooks (docs/adapters/zod.md), checked against the pinned
zod clone in repos/zod. No Docker: the container behaviour is in
test_zod_verifier.py."""

from __future__ import annotations

import inspect
import re
import shlex
import subprocess
from fnmatch import fnmatch
from pathlib import Path

import pytest

from crucible.adapters import get_adapter, zod_lang
from crucible.adapters.base import RepoAdapter
from crucible.adapters.zod import ZodAdapter
from crucible.agents.workdir import _test_helper
from crucible.config import ROOT, Dirs, load_config
from crucible.gates import scope
from crucible.gates._scoring import ere, git_grep
from crucible.stages import plan
from crucible.verifier import canary_file_name, render_canary

ZOD = get_adapter("zod")
EXAMPLE = ROOT / "examples" / "tasks" / "zod-max-decimals"
SCHEMAS = "packages/zod/src/v4/classic/schemas.ts"

MEMBERS = sorted(
    set(RepoAdapter.__annotations__)
    | {n for n, v in vars(RepoAdapter).items() if callable(v) and n[0] != "_"}
)


def test_every_member_exists_with_the_protocol_signature():
    assert len(MEMBERS) >= 40
    for m in MEMBERS:
        getattr(ZOD, m)  # no stub raises
        want = getattr(RepoAdapter, m, None)
        if callable(want):
            got = list(inspect.signature(getattr(ZodAdapter, m)).parameters)
            assert got == list(inspect.signature(want).parameters), m


def test_config_block_names_paths_that_exist_at_the_pin():
    tree = set(
        subprocess.run(
            [
                "git",
                "-C",
                str(ZOD.clone),
                "ls-tree",
                "-r",
                "-d",
                "--name-only",
                ZOD.base_commit,
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
    )
    assert ZOD.source_dirs == ["packages/zod/src"]
    assert all(d in tree for d in ZOD.source_dirs) and ZOD.test_dir in tree
    assert ZOD.artifact_paths == [f"{ZOD.app_dir}/{d}" for d in ZOD.source_dirs]
    assert ZOD.dockerfile_context().extra["pnpm_version"] == "10.12.1"
    assert {"git", "python3"} <= set(ZOD.system_packages)


# ------------------------------------------------------------ source pathspecs


def test_source_pathspecs_leave_out_tests_and_helpers():
    specs = ZOD.source_pathspecs()
    hits = git_grep(ZOD, ZOD.base_commit, "describe\\(|it\\(|test\\(", specs)
    every = git_grep(ZOD, ZOD.base_commit, "describe\\(|it\\(|test\\(", ZOD.source_dirs)
    assert len(every) > 1000  # positive control: the test files are in the dir
    assert not [h for h in hits if "/tests/" in h or ".test." in h]
    assert git_grep(ZOD, ZOD.base_commit, "export const ZodNumber", specs)
    assert git_grep(ZOD, ZOD.base_commit, "Mocker", ZOD.source_dirs)  # v3/tests helper
    assert not git_grep(ZOD, ZOD.base_commit, "class Mocker", specs)


def test_test_sh_restores_exactly_the_test_globs():
    text = (ZOD.templates_dir / "tests" / "test.sh").read_text()
    block = re.search(r"TEST_SPECS=\((.*?)\n\)", text, re.S).group(1)
    specs = re.findall(r'":\(glob\)\$SRC/(.*?)"', block)
    assert [f"{zod_lang.SRC}/{s}" for s in specs] == list(zod_lang.TEST_GLOBS)
    assert f'SRC="{zod_lang.SRC}"' in text and f'TEST_DIR="{ZOD.test_dir}"' in text
    assert f'HIDDEN=("$TESTS_DIR"/{ZOD.feature_test_glob})' in text


# ------------------------------------------------------- hidden tests, canary


def test_feature_names_match_the_glob_and_only_them():
    names = [ZOD.feature_test_name("Max decimals"), canary_file_name(ZOD, "abc123")]
    assert names[0] == "max-decimals-feature.test.ts"
    assert ZOD.feature_test_name("max-decimals") == names[0]
    assert ZOD.feature_test_name("a b") != ZOD.feature_test_name("ab")
    assert all(fnmatch(n, ZOD.feature_test_glob) for n in names)
    for other in (
        "test.sh",
        "grade.py",
        "parser.py",
        "canary.json",
        "Dockerfile",
        "string.test.ts",
    ):
        assert not fnmatch(other, ZOD.feature_test_glob)
    upstream = subprocess.run(
        [
            "git",
            "-C",
            str(ZOD.clone),
            "ls-tree",
            "-r",
            "--name-only",
            ZOD.base_commit,
            ZOD.test_dir,
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert len(upstream) > 80 and not [
        p for p in upstream if fnmatch(Path(p).name, ZOD.feature_test_glob)
    ]


def test_canary_has_a_runtime_and_a_type_only_test():
    text = render_canary(ZOD, "abc123")
    names = ZOD.test_names(text)
    assert len(names) == 2 and names[1] == names[0] + "_type"
    assert re.fullmatch(r"test_r\d_[a-z]+_[a-z]+", names[0])
    attr = re.search(r'Reflect\.get\(z, "(\w+)"\)', text).group(1)
    assert attr.endswith("_abc123")
    assert f"z.object({{ {attr}: z.string() }})" in text
    assert f"toEqualTypeOf<{{ {attr}: number }}>()" in text
    assert render_canary(ZOD, "abc124") != text


def test_test_in_file_and_tagged_for():
    f = "max-decimals-feature.test.ts"
    tid = f"{ZOD.test_dir}/{f}::test_r2_accepts"
    assert ZOD.test_in_file(tid, f)
    assert not ZOD.test_in_file(f"{ZOD.test_dir}/x{f}::test_r2_accepts", f)
    assert not ZOD.test_in_file(f"{ZOD.test_dir}/other.test.ts::{f}", f)
    assert ZOD.tagged_for(tid, "R2") and ZOD.tagged_for(tid, "r2")
    assert ZOD.tagged_for("a.test.ts::suite > test_r5_x", "R5")
    assert not ZOD.tagged_for("a.test.ts::test_r50_x", "R5")
    assert not ZOD.tagged_for("test_r5_feature.test.ts::helper", "R5")


def test_normalize_test_id_from_vitest_output():
    want = "packages/zod/src/v4/classic/tests/string.test.ts::email > rejects"
    for shown in (
        "src/v4/classic/tests/string.test.ts > email > rejects",
        " FAIL  zod  src/v4/classic/tests/string.test.ts > email > rejects",
        "packages/zod/src/v4/classic/tests/string.test.ts > email > rejects",
        "./src/v4/classic/tests/string.test.ts > email > rejects",
        want,
    ):
        assert ZOD.normalize_test_id(shown) == want, shown
    assert ZOD.normalize_test_id("not a test") == "not a test"


VITEST_FILE = """
import { describe, expect, it, test } from "vitest";
import * as z from "zod/v4";
import { prettifyError, type ZodError as E } from "zod/v4";
import * as core from "zod/v4/core";

// test("commented_out", () => {});
const s = "test('in a string', () => {})";

describe("test_r9_group", () => {
  test("test_r1_plain", () => { z.string().email(); z.maxDecimals; });
  it.skip("test_r2_skipped", () => {});
  test.concurrent.fails(`test_r3_template`, () => { z.core.$ZodType; core.util.isObject; });
  test.skipIf(1 > 0)("test_r4_conditional", () => {});
  test(`dynamic ${s}`, () => {});
  foo.test("not_a_test", () => {});
  expect(z._private).toBe(undefined);
});
"""


def test_test_names_reads_vitest_titles():
    assert ZOD.test_names(VITEST_FILE) == [
        "test_r1_plain",
        "test_r2_skipped",
        "test_r3_template",
        "test_r4_conditional",
    ]


def test_names_used_reads_zod_namespaces_and_imports():
    assert ZOD.names_used(VITEST_FILE) == {
        "string",
        "maxDecimals",
        "$ZodType",  # through the core namespace
        "isObject",  # core.util.isObject
        "prettifyError",
        "ZodError",
    }
    assert ZOD.names_used('import { z } from "zod";\nz.email();\nzz.other();') == {
        "email"
    }
    assert ZOD.names_used('import { email } from "./local";\nemail();') == set()


# --------------------------------------------------------- source knowledge


def test_defined_names_at_the_pin():
    names = ZOD.defined_names(ZOD.base_commit)
    assert {
        "ZodNumber",
        "_ZodNumber",
        "string",
        "toJSONSchema",
        "multipleOf",
        "prettifyError",
    } <= names
    assert "function" in names  # `export { _function as function }`
    assert "maxDecimals" not in names and "decimalPlaces" not in names


def test_changed_symbols_of_the_worked_example():
    patch = (EXAMPLE / "solution" / "solution.patch").read_text()
    assert ZOD.changed_symbols(patch) == {
        f"{SCHEMAS}::_ZodNumber",
        f"{SCHEMAS}::ZodNumber",
        f"{SCHEMAS}::decimalPlaces",
    }


def test_changed_symbols_ends_a_declaration_at_its_closing_bracket():
    patch = """diff --git a/x.ts b/x.ts
--- a/x.ts
+++ b/x.ts
@@ -1,6 +1,9 @@ export function first() {
   return 1;
+  // inside first
 }
+import { y } from "./y";
+
 export const second = () => {
+  return 2;
 };
"""
    assert ZOD.changed_symbols(patch) == {"x.ts::first", "x.ts::second"}


def test_foreign_imports():
    assert ZOD.foreign_imports('import { x } from "./util.js";') == []
    assert ZOD.foreign_imports('import * as core from "../core/index.js";') == []
    assert ZOD.foreign_imports('export * from "zod/v4/core";') == []
    assert ZOD.foreign_imports('import lodash from "lodash";') == ["lodash"]
    assert ZOD.foreign_imports('import fs from "node:fs";') == ["node:fs"]
    assert ZOD.foreign_imports('const m = await import("left-pad");') == ["left-pad"]
    assert ZOD.foreign_imports("const s = \"import x from 'y'\";") == []


def test_private_names():
    assert ZOD.private_names("function _helper(a: number) {") == ["_helper"]
    assert ZOD.private_names("  const _cache = new Map();") == ["_cache"]
    assert ZOD.private_names("  private readonly seen: Set<string>;") == ["seen"]
    assert ZOD.private_names("  #count = 0;") == ["#count"]
    assert ZOD.private_names("    inst._zod.check = (payload) => {") == []
    assert ZOD.private_names("export function decimalPlaces(v: number) {") == []


def test_a_key_with_a_quoted_value_is_searched_with_its_value():
    """`format: "isbn"`: the key is everywhere in zod, the value is the new
    part (a key-only probe once rejected a new format with 246 hits)."""
    specs = ZOD.novelty_pathspecs()
    isbn, email = ZOD.novelty_probes(['format: "isbn"', "format: 'email'"])
    assert (
        isbn
        == r"\bformat[[:space:]]*[?]?[[:space:]]*[:=][[:space:]]*" + "[\"'`]isbn[\"'`]"
    )
    assert not git_grep(ZOD, ZOD.base_commit, ere(isbn), specs)
    assert git_grep(ZOD, ZOD.base_commit, ere(email), specs)  # positive control


def test_novelty_probes_find_names_in_the_clone():
    probes = ZOD.novelty_probes(
        [
            "maxDecimals",
            "ZodNumber.multipleOf",
            "unique: true",
            "abc",
            "Expected at most",
        ]
    )
    assert probes == [
        r"\bmaxDecimals\b",
        r"\.multipleOf\b",
        r"\bunique[[:space:]]*[?]?[[:space:]]*:",
        "Expected at most",
    ]
    specs = ZOD.novelty_pathspecs()
    assert not git_grep(ZOD, ZOD.base_commit, ere(probes[0]), specs)
    assert git_grep(ZOD, ZOD.base_commit, ere(probes[1]), specs)  # positive control
    assert git_grep(
        ZOD, ZOD.base_commit, ere(r"\babort[[:space:]]*[?]?[[:space:]]*:"), specs
    )


def test_forbidden_pattern():
    rx = scope.forbidden(ZOD)
    for bad in (
        'import { exec } from "node:child_process";',
        "const r = await fetch(url);",
        "process.env.HOME",
        'require("fs")',
        "const token = API_KEY;",
    ):
        assert rx.search(bad), bad
    for ok in (
        "const f = new Function(src);",
        "// fetches nothing",
        "refetch(x)",
        "inst.check(x)",
    ):
        assert not rx.search(ok), ok


# ------------------------------------------------------- running tests


def test_test_commands():
    assert ZOD.container_test_command == "pnpm exec vitest run --project zod"
    quick = ZOD.quick_test_command(["a-feature.test.ts"])
    assert quick.split() == [
        "CI=1",
        "CRUCIBLE_TYPECHECK=off",
        "pnpm",
        "exec",
        "vitest",
        "run",
        "--config",
        "vitest.crucible.config.ts",
        "--project",
        "zod",
        "--configLoader",
        "runner",
        "--maxWorkers=2",
        "--bail=1",
        f"{ZOD.test_dir}/a-feature.test.ts",
    ]
    assert not set("'\"&|;$") & set(quick)  # the container does no quote removal
    assert ZOD.host_env(Path("/co")) == {}
    argv = ZOD.host_test_argv(Path("/co"))
    assert argv[:3] == ["docker", "run", "--rm"] and "--network" in argv
    assert "/co/packages/zod/src:/app/packages/zod/src:ro" in argv
    assert argv[argv.index("crucible-zod-verifier:e8e206fa33ac") + 1 :] == [
        "pnpm",
        "exec",
        "vitest",
        "run",
        "--config",
        "vitest.crucible.config.ts",
        "--project",
        "zod",
        "--configLoader",
        "runner",
        "--maxWorkers=2",
    ]


def test_verifier_image_bakes_the_config_files_verbatim():
    """The Dockerfile's printf line rebuilds the template file byte for byte
    (run through a real shell)."""
    from crucible.sandbox import render_verifier_dockerfile

    df = render_verifier_dockerfile(ZOD)
    for name, dest in (("vitest.crucible.config.ts", "vitest.crucible.config.ts"),):
        line = next(ln for ln in df.splitlines() if f"> {dest}" in ln)
        cmd = line.split("printf", 1)[1].split(f"> {dest}")[0]
        out = subprocess.run(
            ["sh", "-c", "printf" + cmd], capture_output=True, text=True, check=True
        ).stdout
        assert out == (ZOD.templates_dir / name).read_text()
    assert ".git/info/exclude" in df


def test_test_command_mounts_the_cwd_and_the_report_dir(tmp_path):
    cmd = ZOD.test_command(str(tmp_path / "out" / "j.xml"))
    assert cmd[:2] == ["sh", "-c"]
    words = shlex.split(cmd[2].replace('"$PWD"', "/CWD"))
    assert "/CWD/packages/zod/src:/app/packages/zod/src:ro" in words
    assert f"{tmp_path / 'out'}:/crucible-out" in words
    assert words[-1] == "--outputFile.junit=/crucible-out/j.xml"


def test_crucible_test_helper_runs_the_image_on_the_checkout(tmp_path):
    """The real ./crucible-test, with `docker` replaced by a script that
    prints its arguments and lists the mounted source dir's test file."""
    co = tmp_path / "co"
    ZOD.git_checkout(co)
    feature = co / ZOD.test_dir / "x-feature.test.ts"
    feature.write_text("// hidden test\n")
    (co / "crucible-test").write_text(_test_helper(ZOD))
    (co / "crucible-test").chmod(0o755)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(
        '#!/bin/sh\nfor a in "$@"; do\n  case "$a" in\n'
        '    *:/app/packages/zod/src:ro) src="${a%%:/app/*}"; echo "mount $src";'
        ' ls "$src/v4/classic/tests" | grep feature;;\n  esac\ndone\necho "args $*"\n'
    )
    (bin_dir / "docker").chmod(0o755)
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin"}
    rel = f"{ZOD.test_dir}/x-feature.test.ts"
    out = subprocess.run(
        ["./crucible-test", rel, "-t", "a b"],
        cwd=co,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert (
        f"mount {co.resolve()}/packages/zod/src" in out and "x-feature.test.ts" in out
    )
    assert out.strip().endswith(f"--maxWorkers=2 {rel} -t a b")
    base = subprocess.run(
        ["./crucible-test", "--baseline", rel],
        cwd=co,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    mount = re.search(r"mount (\S+)", base).group(1)
    assert not mount.startswith(str(co.resolve())) and "x-feature.test.ts" in base
    assert not Path(mount).exists()  # the baseline copy is removed afterwards


# --------------------------------------------------------- planner inputs


def test_subsystem_paths_exist_and_cover_the_source():
    files = set(
        subprocess.run(
            [
                "git",
                "-C",
                str(ZOD.clone),
                "ls-tree",
                "-r",
                "--name-only",
                ZOD.base_commit,
                "packages/zod/src",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
    )
    assert 6 <= len(ZOD.subsystems) <= 8
    assert len({s.key for s in ZOD.subsystems}) == len(ZOD.subsystems)
    for s in ZOD.subsystems:
        assert s.paths and set(s.paths) <= files, s.key


def test_seed_ideas_cover_the_plan_constraints(tmp_path):
    ideas = ZOD.seed_ideas()
    keys = {s.key for s in ZOD.subsystems}
    assert len(ideas) >= 6 and all(i["subsystem"] in keys for i in ideas)
    assert {"new-public-api", "extension", "behaviour-change"} == {
        i["change_kind"] for i in ideas
    }
    assert sum(i["depth"] in ("paired", "cross-cutting") for i in ideas) >= 3
    assert all(
        set(i) == {"name", "subsystem", "change_kind", "depth", "text"} for i in ideas
    )
    cfg = load_config()
    plan.plan(ZOD, cfg, cfg.plan_count, Dirs(out=tmp_path))
    import json

    check = json.loads((tmp_path / "work" / "plan.json").read_text())["plan_check"]
    assert check["passed"], check


def test_seed_ideas_are_new_at_the_pin():
    specs = ZOD.novelty_pathspecs()
    for idea in ZOD.seed_ideas():
        for probe in ZOD.novelty_probes([idea["name"]]):
            assert not git_grep(ZOD, ZOD.base_commit, ere(probe), specs), idea["name"]


def test_code_map_lists_modules_and_their_tests(tmp_path):
    cm = ZOD.code_map(ZOD.checkout(tmp_path / "co"))
    assert "ZodNumber" in cm.modules[SCHEMAS] and "number" in cm.modules[SCHEMAS]
    assert (
        "toJSONSchema"
        in cm.modules["packages/zod/src/v4/core/json-schema-processors.ts"]
    )
    assert not [
        m
        for m in cm.modules
        if "/tests/" in m or "/locales/" in m and not m.endswith("index.ts")
    ]
    assert f"{ZOD.test_dir}/number.test.ts" in cm.tests_for[SCHEMAS]
    assert not [t for t in cm.tests_for[SCHEMAS] if "/v3/" in t]
    text = cm.to_prompt("number-checks")
    assert "v4/core/checks.ts" in text and "to-json-schema" not in text


@pytest.mark.parametrize("name", ["click", "zod"])
def test_adapter_lookup_still_works(name):
    assert get_adapter(name).name == name


# ------------------------------------------------------- elapsed-time tests

# Hits of ELAPSED_TIME_CALLS at the pin that measure no duration, as
# file:line at the pinned commit.
NOT_A_DURATION = {
    "packages/zod/src/v3/tests/Mocker.ts:25": "a random Date value",
    "packages/zod/src/v4/core/tests/compile.test.ts:121": "Date.now() is a value to parse",
}
# Left out on the time-budget half of the rule, which no grep finds.
TIME_BUDGET_ONLY = {
    "packages/zod/src/v4/core/tests/compile-differential.test.ts::assert mode"
    " agrees with the parser and the runtime across generated schemas"
}
_TEST_CALL = re.compile(r"\s*(?:test|it)(?:\.\w+)*\(\s*([\"'`])(.*?)\1")


def _enclosing_test(path: str, line: int) -> str | None:
    """Title of the last test call that opens at or before `line`."""
    text = subprocess.run(
        ["git", "-C", str(ZOD.clone), "show", f"{ZOD.base_commit}:{path}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    titles = [
        m.group(2) for ln in text.splitlines()[:line] if (m := _TEST_CALL.match(ln))
    ]
    return titles[-1] if titles else None


def test_every_elapsed_time_test_at_the_pin_is_left_out():
    specs = [f":(glob){g}" for g in zod_lang.TEST_GLOBS]
    hits = git_grep(ZOD, ZOD.base_commit, zod_lang.ELAPSED_TIME_CALLS, specs)
    assert len(hits) >= 10  # positive control: the grep reached the test files
    found: set[str] = set()
    for hit in hits:
        path, line, _ = hit.split(":", 2)
        if f"{path}:{line}" in NOT_A_DURATION:
            continue
        title = _enclosing_test(path, int(line))
        ids = {
            t
            for t in zod_lang.ELAPSED_TIME_TESTS
            if t.startswith(f"{path}::")
            and (t.endswith(f"::{title}") or t.endswith(f" > {title}"))
        }
        assert ids, f"{hit}: test {title!r} is not in ELAPSED_TIME_TESTS"
        found |= ids
    assert set(zod_lang.ELAPSED_TIME_TESTS) - found == TIME_BUDGET_ONLY
    for key in NOT_A_DURATION:  # stale entries would hide nothing
        assert key in {":".join(h.split(":", 2)[:2]) for h in hits}


def test_parse_results_drops_the_elapsed_time_tests(tmp_path):
    left_out = next(iter(zod_lang.ELAPSED_TIME_TESTS))
    path, name = left_out.split("::", 1)
    junit = tmp_path / "junit.xml"
    junit.write_text(
        "<testsuites><testsuite>"
        f'<testcase classname="{path}" name="{name}"><failure/></testcase>'
        f'<testcase classname="{path}" name="kept"/>'
        "</testsuite></testsuites>"
    )
    assert ZOD.parse_results(str(junit)) == {f"{path}::kept": "passed"}
