"""The repository hooks (docs/ADAPTERS.md): click's behaviour through each
one, proof that the core calls the hook (an adapter that changes only that
hook changes the result), and the baseline-only stubs. No Docker."""

from __future__ import annotations

import inspect
import shlex
import subprocess
import sys
import tomllib
from fnmatch import fnmatch
from pathlib import Path

import pytest

from crucible.adapters import get_adapter
from crucible.adapters.base import RepoAdapter
from crucible.adapters.baseline_only import BaselineOnlyAdapter
from crucible.adapters.click import ClickAdapter
from crucible.agents import runner
from crucible.agents.workdir import _test_helper, new_test_files
from crucible.config import load_config
from crucible.gates import leak, novelty, scope, traceability
from crucible.gates._scoring import caught_by_tag
from crucible.gates.pregate import tagged_catch
from crucible.models import ScenarioResult
from crucible.stages.package import render_task_toml
from crucible.verifier import assemble_tests_dir, canary_file_name

CLICK = get_adapter("click")

MEMBERS = sorted(
    set(RepoAdapter.__annotations__)
    | {n for n, v in vars(RepoAdapter).items() if callable(v) and n[0] != "_"}
)
# What the baseline stage runs on; every other member is a later-stage hook.
BASELINE = {
    "name",
    "language",
    "repo_url",
    "license",
    "base_commit",
    "base_version",
    "source_dirs",
    "artifact_paths",
    "app_dir",
    "test_dir",
    "clone",
    "templates_dir",
    "prompts_dir",
    "expected_baseline_passed",
    "runner_log",
    "checkout",
    "git_checkout",
    "dockerfile_context",
    "source_pathspecs",
    "test_command",
    "parse_results",
}


def _methods() -> list[str]:
    return [m for m in MEMBERS if callable(getattr(RepoAdapter, m, None))]


class _StubsOnly(BaselineOnlyAdapter):
    """BaselineOnlyAdapter as it ships, whichever registered adapters still
    derive from it (a config block it can read; nothing filled in)."""

    name, language, runner_log = "jsoncpp", "cpp", "ctest.log"

    def test_command(self, junit_path: str) -> list[str]:
        return ["true", junit_path]


def _still_stubbed(name: str) -> bool:
    """True while the adapter inherits any later-stage hook from
    BaselineOnlyAdapter. A full adapter may still derive from it to reuse
    the baseline-stage members (jsoncpp does)."""
    cls = type(get_adapter(name))
    return any(
        # None: an instance attribute set in __init__ (click's subsystems).
        inspect.getattr_static(cls, m, None)
        is inspect.getattr_static(BaselineOnlyAdapter, m)
        for m in MEMBERS
        if m not in BASELINE
    )


# Every registered adapter is either full or baseline-only; the tests below
# follow what each one is, so a branch that fills one in stays green.
REGISTERED = sorted(load_config().repos)
FULL = [n for n in REGISTERED if not _still_stubbed(n)]
STUBBED = ["(BaselineOnlyAdapter)", *(n for n in REGISTERED if n not in FULL)]


def _adapter(name: str):
    return _StubsOnly() if name == STUBBED[0] else get_adapter(name)


# ----------------------------------------------------- protocol and stubs


@pytest.mark.parametrize("name", FULL)
def test_full_adapter_implements_every_member_with_the_protocol_signature(name):
    assert len(MEMBERS) >= 40 and BASELINE <= set(MEMBERS)  # the protocol was read
    assert "click" in FULL
    a = get_adapter(name)
    assert [m for m in MEMBERS if not hasattr(a, m)] == []
    for m in _methods():
        want = list(inspect.signature(getattr(RepoAdapter, m)).parameters)
        assert list(inspect.signature(getattr(type(a), m)).parameters) == want, m


def test_click_reads_its_runner_pin_from_the_config_block(monkeypatch):
    """A key RepoConfig does not name (pytest_version) stays in model_extra
    for the adapter that owns it."""
    import crucible.adapters.click as click_module

    raw = load_config().model_dump()
    raw["repos"]["click"]["pytest_version"] = "1.2.3"
    cfg = type(load_config()).model_validate(raw)
    monkeypatch.setattr(click_module, "load_config", lambda: cfg)
    assert ClickAdapter().dockerfile_context().extra == {"pytest_version": "1.2.3"}
    assert CLICK.dockerfile_context().extra == {"pytest_version": "9.2.0"}


@pytest.mark.parametrize("name", STUBBED)
def test_baseline_only_adapter_stubs_every_later_hook(name):
    a = _adapter(name)
    assert isinstance(a, BaselineOnlyAdapter)
    for m in sorted(BASELINE):
        getattr(a, m)  # the baseline stage needs these: they must not raise
    stubs = [m for m in MEMBERS if m not in BASELINE]
    assert len(stubs) >= 20
    for m in stubs:
        with pytest.raises(NotImplementedError, match="^baseline stage only$"):
            attr = getattr(a, m)
            # An attribute of the protocol must raise when read, not hand
            # the core a bound method.
            assert m not in RepoAdapter.__annotations__, f"{m} did not raise"
            attr(*[None] * len(inspect.signature(attr).parameters))
    for m in _methods():
        want = list(inspect.signature(getattr(RepoAdapter, m)).parameters)
        assert list(inspect.signature(getattr(type(a), m)).parameters) == want, m


# ------------------------------------------------- hidden tests and canary


def test_feature_test_glob_matches_hidden_files_and_canary_only():
    names = [CLICK.feature_test_name("Byte size"), canary_file_name(CLICK, "abc123")]
    assert names[0] == "test_byte_size_feature.py"
    assert all(fnmatch(n, CLICK.feature_test_glob) for n in names)
    assert not fnmatch("test_basic.py", CLICK.feature_test_glob)


def test_harvest_keeps_only_files_the_glob_matches(tmp_path):
    co = tmp_path / "co"
    (co / "t").mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=co, check=True)
    (co / "t" / "a.test.ts").write_text("a")
    (co / "t" / "b.py").write_text("b")

    class Ts:
        test_dir, feature_test_glob = "t", "*.test.ts"

    assert new_test_files(Ts(), co) == {"a.test.ts": "a"}


def test_canary_file_and_text_come_from_the_adapter(tmp_path):
    class Ts(ClickAdapter):
        def feature_test_name(self, slug: str) -> str:
            return f"{slug}.test.ts"

        def render_canary(self, tests: list[tuple[str, str]]) -> str:
            return "".join(
                f"it('{n}', () => expect({a!r}).toBe(0))\n" for n, a in tests
            )

    ts = Ts()
    name = canary_file_name(ts, "abc123")
    assert name.endswith(".test.ts") and name != canary_file_name(ts, "abc123", {name})
    d = assemble_tests_dir(ts, tmp_path / "t", {"x.test.ts": "x"}, "abc123")
    assert (d / name).read_text().startswith("it('test_r")
    assert (d / "x.test.ts").read_text() == "x"


def test_setter_harvest_names_the_hidden_file_through_the_adapter(tmp_path):
    import json

    from crucible.agents.setter import harvest_task
    from crucible.agents.workdir import OUT, prepare_checkout

    class Ts(ClickAdapter):
        feature_test_glob = "*.test.ts"

        def feature_test_name(self, slug: str) -> str:
            return f"{slug}.test.ts"

    a = Ts()
    cwd = prepare_checkout(a, tmp_path / "w")
    init = cwd / "src" / "click" / "__init__.py"
    init.write_text(init.read_text() + "X = 1\n")
    (cwd / "tests" / "draft.test.ts").write_text("it('test_r1_x')\n")
    (cwd / OUT).mkdir()
    req = [{"id": "R1", "name": "n", "text": "t"}]
    (cwd / OUT / "requirements.json").write_text(json.dumps(req))
    (cwd / OUT / "instruction.md").write_text("# T\n")
    (cwd / OUT / "meta.json").write_text(json.dumps({"title": "T", "slug": "my-x"}))
    files = harvest_task(a, cwd)
    assert files["feature/my-x.test.ts"] == "it('test_r1_x')\n"
    assert [k for k in files if k.startswith("feature/")] == ["feature/my-x.test.ts"]


def test_make_test_lists_finds_each_shipped_canary_through_the_adapter(tmp_path):
    import importlib.util
    import json

    from crucible.config import ROOT

    path = ROOT / "tools" / "make_test_lists.py"
    spec = importlib.util.spec_from_file_location("make_test_lists", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    listed = sorted((ROOT / "tasks").glob("*/tests/canary.json"))
    assert len(listed) >= 6
    for f in listed:
        cand = json.loads(
            (ROOT / "evidence" / f.parent.parent.name / "candidate.json").read_text()
        )
        nonce = cand["canary_nonce"]
        want = canary_file_name(CLICK, nonce, {cand["feature_test_file"]})
        assert tool._find_canary(CLICK, f.parent) == (f.parent / want, nonce)

    class NoMatch(ClickAdapter):
        def test_in_file(self, test_id: str, file_name: str) -> bool:
            return False

    with pytest.raises(SystemExit, match="expected one canary file"):
        tool._find_canary(NoMatch(), listed[0].parent)

    class Ts(ClickAdapter):
        feature_test_glob = "*.test.ts"

        def test_in_file(self, test_id: str, file_name: str) -> bool:
            return test_id.startswith(f"{file_name} > ")

    d = tmp_path / "tests"
    d.mkdir()
    (d / "canary.json").write_text(json.dumps(["help_layout.test.ts > test_r3_x"]))
    (d / "help_layout.test.ts").write_text('it("test_r3_x", () => f("w_abc123"))\n')
    (d / "feature.test.ts").write_text("it('test_r1_y')\n")
    assert tool._find_canary(Ts(), d) == (d / "help_layout.test.ts", "abc123")


def test_test_in_file_reads_the_junit_classname():
    f = "test_x_feature.py"
    assert CLICK.test_in_file("tests.test_x_feature::test_r1_a", f)
    assert CLICK.test_in_file("tests.test_x_feature.TestA::test_r1_a", f)
    assert not CLICK.test_in_file("tests.test_x_featurex::test_r1_a", f)
    assert not CLICK.test_in_file("tests.test_y_feature::test_x_feature", f)


def test_tagged_for_click_and_in_the_gates():
    assert CLICK.tagged_for("tests.test_x_feature::test_r5_rejects", "R5")
    assert CLICK.tagged_for("tests.test_x_feature::test_r5_rejects", "r5")
    assert not CLICK.tagged_for("tests.test_x_feature::test_r50_rejects", "R5")
    assert not CLICK.tagged_for("tests.test_r5_feature::helper", "R5")

    class Vitest(ClickAdapter):
        def tagged_for(self, test_id: str, requirement: str) -> bool:
            return test_id.endswith(f"> test_{requirement.lower()}_x")

    vitest_id = "a.test.ts::suite > test_r5_x"
    r = ScenarioResult(scenario="w", reward=0.5, f2p_failed=[vitest_id])
    assert not caught_by_tag(CLICK, r, "R5") and not tagged_catch(CLICK, r, "R5")
    assert caught_by_tag(Vitest(), r, "R5") and tagged_catch(Vitest(), r, "R5")


def test_report_caught_by_reads_tags_through_the_adapter():
    from crucible.stages.report import _caught_by

    # A file stem that contains the tag is not a tagged test (click: `::test_r5_`).
    row = {"f2p_failed": ["tests.test_r5_x_feature::test_a", "tests.t::test_r5_b"]}
    assert _caught_by(CLICK, row, "R5") == (["tests.t::test_r5_b"], True)
    assert _caught_by(CLICK, row, None) == (row["f2p_failed"], False)

    class Vitest(ClickAdapter):
        def tagged_for(self, test_id: str, requirement: str) -> bool:
            return test_id.endswith(f"> test_{requirement.lower()}_x")

    vrow = {"f2p_failed": ["a.test.ts::s > test_r5_x", "b.test.ts::s > other"]}
    assert _caught_by(Vitest(), vrow, "R5") == (["a.test.ts::s > test_r5_x"], True)
    assert _caught_by(CLICK, vrow, "R5") == (vrow["f2p_failed"], False)


def test_traceability_reads_tests_and_names_through_the_adapter(example_ws):
    ws, cand = example_ws
    assert traceability.run(cand, ws, CLICK).passed

    class Untagged(ClickAdapter):
        def test_names(self, source: str) -> list[str]:
            return [*super().test_names(source), "helper"]

    assert traceability.run(cand, ws, Untagged()).metrics["untagged"] == 1

    ws.instruction.write_text(ws.instruction.read_text().replace("ByteSize", "it"))
    assert traceability.run(cand, ws, CLICK).metrics["unmentioned_names"] == 1

    class NoNames(ClickAdapter):
        def names_used(self, source: str) -> set[str]:
            return set()

    class Known(ClickAdapter):
        def defined_names(self, ref: str) -> set[str]:
            return super().defined_names(ref) | {"ByteSize"}

    for a in (NoNames(), Known()):
        assert traceability.run(cand, ws, a).metrics["unmentioned_names"] == 0


# ------------------------------------------------------- source knowledge


MAGIC_SPECS = [
    # zod's shape: the source tree minus its test files
    ["src", ":(exclude,glob)src/**/*.test.*", ":(exclude,glob)src/**/tests/**"],
    ["src", ":(exclude,glob)src/**/tests"],  # a whole-path match only
    ["src", ":(exclude)src/a", ":!*.spec.*", ":^src/m.ts"],
    ["src", ":(exclude,glob)src/[ab]/*.ts", ":(exclude,glob)src/?.ts"],
    ["src", ":!*.spec.*"],  # without glob magic `*` crosses directories
    ["src", ":(exclude)src/a/*.ts"],  # also src/a/tests/t.ts, unlike glob
    [":(glob)src/*/x.ts", "docs"],
]


def test_source_listing_and_scope_follow_git_pathspec_magic(tmp_path):
    from crucible.gates._scoring import included_paths, source_files, under

    up = tmp_path / "up"
    names = [
        "src/m.ts",
        "src/m.test.ts",
        "src/a/x.ts",
        "src/a/x.spec.ts",
        "src/a/tests/t.ts",
        "src/b/__tests__/deep/u.ts",
        "src/tests/top.ts",
        "src/a/testsfoo.ts",
        "src/b/y.ts",
        "docs/d.md",
    ]
    for n in names:
        (up / n).parent.mkdir(parents=True, exist_ok=True)
        (up / n).write_text(n)
    (up / "src" / "empty.ts").write_text("")  # an empty file is still source
    who = ["-c", "user.name=t", "-c", "user.email=t@localhost"]
    for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "x"]):
        subprocess.run(["git", *who, *cmd], cwd=up, check=True, capture_output=True)

    class Magic(ClickAdapter):
        specs: list[str] = []

        def source_pathspecs(self) -> list[str]:
            return list(self.specs)

    a = Magic()
    a.clone, a.base_commit = up, "HEAD"
    every = [*names, "src/empty.ts"]
    for specs in MAGIC_SPECS:
        a.specs = specs
        listed = source_files(a)  # git applies the magic: the oracle for under()
        assert 0 < len(listed) < len(every), specs
        assert [p for p in every if under(p, specs)] == [
            p for p in every if p in listed
        ], specs
    a.specs = MAGIC_SPECS[0]
    assert "src/empty.ts" in source_files(a)
    assert not any(".test." in p or "/tests/" in p for p in source_files(a))
    assert included_paths(MAGIC_SPECS[0]) == ["src"]
    assert included_paths(MAGIC_SPECS[-1]) == ["src/*/x.ts", "docs"]
    with pytest.raises(RuntimeError, match="listing the source failed"):
        source_files(a, "no-such-ref")

    # click: the same files `git ls-tree` lists, and the same prompt text
    old = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", CLICK.base_commit, "--", "src/click"],
        cwd=CLICK.clone,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert source_files(CLICK) == old and "src/click/py.typed" in old
    assert runner.source_text(CLICK) == "`src/click/`"
    a.specs = MAGIC_SPECS[0]
    assert runner.source_text(a) == "`src/`"


def test_click_source_knowledge_hooks():
    assert CLICK.foreign_imports("import requests") == ["requests"]
    assert CLICK.foreign_imports("import os, click.types as t") == []
    assert CLICK.foreign_imports("from . import core") == []
    assert CLICK.private_names("    def _split(self):") == ["_split"]
    assert CLICK.private_names("    def __init__(self):") == []
    names = CLICK.defined_names(CLICK.base_commit)
    assert {"Option", "Context", "echo"} <= names and "ByteSize" not in names
    head = "--- a/m.py\n+++ b/m.py\n@@ -1,2 +1,3 @@\n def foo():\n     return 1\n"
    assert CLICK.changed_symbols(head + "+    x = 2\n") == {"m.py::foo"}
    # An import after a definition belongs to no symbol.
    assert CLICK.changed_symbols(head + "+import sys\n") == set()


def test_baseline_only_git_checkout_is_one_commit_of_the_pinned_tree(tmp_path):
    up = tmp_path / "up"
    up.mkdir()

    def git(*args: str, cwd: Path = up) -> str:
        who = ["-c", "user.name=t", "-c", "user.email=t@localhost"]
        cmd = ["git", *who, *args]
        return subprocess.run(
            cmd, cwd=cwd, check=True, capture_output=True, text=True
        ).stdout

    git("init", "-q")
    (up / "CMakeLists.txt").write_text("pinned\n")
    git("add", "-A")
    git("commit", "-q", "-m", "pinned")
    (up / "later.txt").write_text("later\n")
    git("add", "-A")
    git("commit", "-q", "-m", "later")
    a = get_adapter("jsoncpp")
    a.clone, a.base_commit = up, git("rev-parse", "HEAD~1").strip()
    co = a.git_checkout(tmp_path / "co")
    assert (co / "CMakeLists.txt").read_text() == "pinned\n"
    assert not (co / "later.txt").exists()
    assert git("log", "--format=%s", cwd=co) == "baseline\n"


def test_scope_and_leak_read_lines_through_the_adapter(example_ws):
    ws, cand = example_ws
    cfg = load_config()
    patch = ws.solution.read_text()
    ws.solution.write_text(
        patch.replace("+import re\n", "+import re\n+import yaml\n", 1)
    )
    g = scope.run(CLICK, cand, ws, cfg)
    assert not g.passed and "third-party-import" in Path(g.details_path).read_text()

    class Allowed(ClickAdapter):
        def foreign_imports(self, line: str) -> list[str]:
            return []

    assert scope.run(Allowed(), cand, ws, cfg).passed

    ws.solution.write_text(patch)
    ws.instruction.write_text(ws.instruction.read_text() + "\nSee `self`.\n")
    assert leak.run(cand, ws, 30, CLICK).passed

    class Private(ClickAdapter):
        def private_names(self, line: str) -> list[str]:
            return ["self"]

    assert leak.run(cand, ws, 30, Private()).metrics["private_names"] == 1


def test_forbidden_pattern_is_the_adapters_plus_secrets():
    rx = scope.forbidden(CLICK)
    assert rx.search("import socket") and rx.search("token = API_KEY")

    class Node(ClickAdapter):
        forbidden_pattern = r"\bchild_process\b"

    rx = scope.forbidden(Node())
    assert rx.search("require('child_process')") and rx.search("password = x")
    assert not rx.search("import socket")


def test_nearest_existing_uses_defined_names():
    class Few(ClickAdapter):
        def defined_names(self, ref: str) -> set[str]:
            return {"Alpha", "_alphabet", "Beta"}

    assert novelty.nearest_existing(Few(), ["alpha"])[:1] == ["Alpha"]
    assert "_alphabet" not in novelty.nearest_existing(Few(), ["alpha"])


# ------------------------------------------------------------ running tests


def test_click_test_commands():
    assert CLICK.container_test_command == "python -m pytest"
    assert CLICK.quick_test_command(["a.py", "b.py"]) == (
        "PYTHONDONTWRITEBYTECODE=1 python -m pytest tests/a.py tests/b.py"
        " -x -q -p no:cacheprovider"
    )
    co = Path("/co")
    assert CLICK.host_env(co) == {
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": "/co/src",
    }
    assert CLICK.host_test_argv(co) == [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
    ]


def test_agents_may_run_the_adapters_test_command():
    assert "Bash(python -m pytest:*)" in runner.edit_allowed(CLICK)

    class Pnpm(ClickAdapter):
        container_test_command = "pnpm exec vitest"

    allowed = runner.edit_allowed(Pnpm())
    assert "Bash(pnpm exec vitest:*)" in allowed
    assert not any("pytest" in a for a in allowed)


def test_agent_env_takes_language_settings_from_the_adapter(monkeypatch):
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)
    assert "PYTHONDONTWRITEBYTECODE" not in runner.agent_env({})
    assert runner.agent_env(CLICK.host_env(Path("/co")))["PYTHONPATH"] == "/co/src"


def test_test_helper_click_text():
    text = _test_helper(CLICK)
    assert "export PYTHONDONTWRITEBYTECODE=1\n" in text
    assert "export PYTHONPATH=''\"$ROOT\"/src\n" in text
    argv = f'{shlex.quote(sys.executable)} -m pytest -p no:cacheprovider "$@"'
    assert argv in text


def test_test_helper_puts_the_checkout_into_env_and_argv(tmp_path):
    class Docker(ClickAdapter):
        def host_env(self, checkout: Path) -> dict[str, str]:
            return {"CO_LIB": str(checkout / "lib")}

        def host_test_argv(self, checkout: Path) -> list[str]:
            script = 'printf "%s|%s|%s" "$CO_LIB" "$0" "$1"'
            return ["sh", "-c", script, f"{checkout}:/app"]

    co = tmp_path / "w"
    co.mkdir()
    (co / "crucible-test").write_text(_test_helper(Docker()))
    (co / "crucible-test").chmod(0o755)
    out = subprocess.run(
        ["./crucible-test", "one"], cwd=co, capture_output=True, text=True, check=True
    ).stdout
    root = str(co.resolve())
    assert out == f"{root}/lib|{root}:/app|one"


def test_sandbox_reads_the_adapters_log_and_report(tmp_path):
    from crucible.sandbox import Scenario, _read_logs

    (tmp_path / "pytest.log").write_text("pytest runs as: nobody\n")
    (tmp_path / "vitest.log").write_text("vitest runs as: nobody\n")
    (tmp_path / "junit.xml").write_text("<testsuite/>")

    class Vitest:
        runner_log = "vitest.log"

        def parse_results(self, report_path: str) -> dict[str, str]:
            return {"a.test.ts::t": "passed"}

    for a, runs_as, statuses in (
        (CLICK, "pytest runs as: nobody", {}),
        (Vitest(), "vitest runs as: nobody", {"a.test.ts::t": "passed"}),
    ):
        r = ScenarioResult(scenario="s")
        _read_logs(tmp_path, Scenario("s", want_statuses=True), r, a)
        assert (r.runs_as, r.statuses) == (runs_as, statuses)


def test_sandbox_passes_artifacts_and_hidden_test_glob(tmp_path, monkeypatch):
    import crucible.sandbox as sb

    seen = []

    def fake_run(cmd, **kw):
        seen.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, b"", b"no")

    monkeypatch.setattr(sb, "build_image", lambda adapter: "img")
    monkeypatch.setattr(sb.subprocess, "run", fake_run)

    class Cpp(ClickAdapter):
        artifact_paths = ["/app/src", "/app/include"]
        feature_test_glob = "*_feature.cpp"

    sb._run_scenario(Cpp(), tmp_path, sb.Scenario("m", quick_cmd="ctest"))
    run = seen[0]
    env = [run[i + 1] for i, w in enumerate(run) if w == "-e"]
    assert "ARTIFACTS=/app/src /app/include" in env
    assert "HIDDEN_TESTS=*_feature.cpp" in env and "QUICK_CMD=ctest" in env


# ------------------------------------------------- prompts and templates


def test_prompts_come_from_the_adapters_dir_when_it_has_one(tmp_path):
    shared = (runner.PROMPTS / "solver.md").read_text()
    assert not CLICK.prompts_dir.exists()  # click uses the shared prompts
    assert runner.prompt_text("solver", CLICK.prompts_dir) == shared
    (tmp_path / "solver.md").write_text("own {source_dirs}")
    assert runner.render("solver", {"source_dirs": "x"}, tmp_path) == "own x"
    assert runner.prompt_text("judge", tmp_path) == runner.prompt_text("judge")
    (tmp_path / "workdir_rules.md").write_text("rules{helper_commands}")
    assert runner.workdir_rules(False, tmp_path) == "rules"


def test_every_agent_takes_prompts_command_and_env_from_the_adapter(
    example_ws, tmp_path, monkeypatch
):
    """Each agent renders the adapter's own prompt files, allows the
    adapter's test command and runs with the adapter's environment."""
    from crucible.agents import ablator, breaker, judge, repair, setter, solver
    from crucible.config import Dirs

    ws, cand = example_ws
    own = tmp_path / "prompts"
    own.mkdir()
    for name in ("setter", "solver", "breaker", "ablator", "repair"):
        (own / f"{name}.md").write_text(f"{name}:{{workdir_rules}}")
    (own / "setter.md").write_text(
        "setter:{workdir_rules}|{instruction_style}|{feature_test_example}"
        "|{container_test_command}"
    )
    (own / "judge.md").write_text("judge:{gates}")
    (own / "workdir_rules.md").write_text("own-rules")
    (own / "instruction_style.md").write_text("own-style")

    class Own(ClickAdapter):
        container_test_command = "own-test"

        def __init__(self) -> None:
            super().__init__()
            self.prompts_dir = own

        def feature_test_name(self, slug: str) -> str:
            return f"{slug}.own.ts"

        def host_env(self, checkout: Path) -> dict[str, str]:
            return {"OWN": str(checkout)}

    class Captured(Exception):
        pass

    seen = {}

    def invoke(agent, prompt, inputs, **kw):
        seen[agent] = (prompt, kw["allowed"], kw.get("env_extra"))
        raise Captured

    monkeypatch.setattr(runner, "invoke", invoke)
    a, cfg = Own(), load_config()
    calls = [
        lambda: setter.run(
            a, cfg, Dirs(out=tmp_path), cand.slot, code_map="", taken=[], label="x"
        ),
        lambda: solver.run(a, cfg, ws, cand, 1),
        lambda: breaker.run(a, cfg, ws, cand, 1),
        lambda: ablator.run(a, cfg, ws, cand, 1),
        lambda: repair.run(a, cfg, ws, cand, 1, ["G10"], "f"),
        lambda: judge.run(
            a,
            cfg,
            ws,
            cand,
            1,
            gates="g",
            nearest="",
            solver_failures="",
            survivors="",
        ),
    ]
    for call in calls:
        with pytest.raises(Captured):
            call()
    assert seen.pop("judge") == ("judge:g", [], None)
    want = {a: f"{a}:own-rules" for a in ("ablator", "breaker", "repair", "solver")}
    want["setter"] = "setter:own-rules|own-style|<slug>.own.ts|own-test"
    assert sorted(seen) == sorted(want)
    for agent, (prompt, allowed, env_extra) in seen.items():
        assert prompt == want[agent], agent
        assert "Bash(own-test:*)" in allowed, agent
        assert env_extra(Path("/co")) == {"OWN": "/co"}, agent


def test_setter_preflight_runs_the_adapters_suite_on_the_host(tmp_path, monkeypatch):
    """host_failures: test_command in a fresh checkout, with host_env, read
    back with parse_results; kept per repository beside the ledger."""
    import json

    from crucible import ledger
    from crucible.agents import setter
    from crucible.config import Dirs

    monkeypatch.setattr(ledger, "LEDGER_DIR", tmp_path / "ledger")
    monkeypatch.setenv("CRUCIBLE_MODE", "record")

    class Sh(ClickAdapter):
        def checkout(self, dest: Path, commit: str | None = None) -> Path:
            dest.mkdir(parents=True)
            return dest

        def host_env(self, checkout: Path) -> dict[str, str]:
            return {"OWN": f"env-{checkout.name}"}

        def test_command(self, junit_path: str) -> list[str]:
            return ["sh", "-c", 'printf "%s %s" "$OWN" "$PWD" > "$0"', junit_path]

        def parse_results(self, report_path: str) -> dict[str, str]:
            env, cwd = Path(report_path).read_text().split(" ")
            ok = env == "env-repo" and Path(cwd).name == "repo"
            return {"t::a": "failed" if ok else "passed", "t::b": "passed"}

    assert setter.host_failures(Sh(), Dirs(out=tmp_path)) == ["t::a"]
    kept = json.loads((tmp_path / "ledger" / "host" / "click.json").read_text())
    assert kept["failures"] == ["t::a"] and kept["tests"] == 2


def test_package_and_sandbox_read_every_template_from_the_adapter(tmp_path):
    from conftest import build_example_ws

    from crucible.config import Dirs
    from crucible.sandbox import render_verifier_dockerfile
    from crucible.stages.package import package

    tpl = tmp_path / "tpl"
    for rel, text in {
        "solution/solve.sh": "own solve\n",
        "environment/Dockerfile.j2": "FROM {{ base_image }}-env\n",
        "tests/Dockerfile.j2": "FROM {{ base_image }}-tests\nCOPY . /tests/\n",
    }.items():
        (tpl / rel).parent.mkdir(parents=True, exist_ok=True)
        (tpl / rel).write_text(text)
    own = ClickAdapter()
    own.templates_dir = tpl
    img = own.base_image
    assert render_verifier_dockerfile(own) == f"FROM {img}-tests\n"

    dirs = Dirs(out=tmp_path / "out")
    ws, cand = build_example_ws(dirs.work / "click-bytesize-type")
    cand.status = "shipped"
    ws.save(cand)
    (task,) = package(own, load_config(), dirs)
    assert (task / "solution" / "solve.sh").read_text() == "own solve\n"
    assert (task / "environment" / "Dockerfile").read_text() == f"FROM {img}-env\n"
    tests_dockerfile = (task / "tests" / "Dockerfile").read_text()
    assert tests_dockerfile == f"FROM {img}-tests\nCOPY . /tests/\n"


def test_set_gates_keep_distinct_tasks_by_the_adapters_symbols(tmp_path, monkeypatch):
    from conftest import build_example_ws

    from crucible.config import Dirs
    from crucible.gates import cross_task, variation
    from crucible.stages.package import package, set_gates

    kept = []
    monkeypatch.setattr(cross_task, "run", lambda a, wss, d: kept.append(wss))
    monkeypatch.setattr(variation, "run", lambda a, cands, wss, cfg, d: None)

    class Same(ClickAdapter):
        def changed_symbols(self, patch: str) -> set[str]:
            return {"m.py::Same"}

    class Disjoint(ClickAdapter):
        def changed_symbols(self, patch: str) -> set[str]:
            return set()

    for a, want in ((Disjoint(), ["click-a", "click-b"]), (Same(), ["click-a"])):
        dirs = Dirs(out=tmp_path / type(a).__name__)
        for cid in ("click-a", "click-b"):
            ws, cand = build_example_ws(dirs.work / cid)
            cand.id, cand.status = cid, "shipped"
            ws.save(cand)
        package(a, load_config(), dirs)
        set_gates(a, load_config(), dirs)
        assert [ws.root.name for ws in kept.pop()] == want
        assert sorted(p.name for p in dirs.tasks.iterdir()) == want


def test_task_toml_lists_every_artifact_path_and_reads_own_template(
    example_ws, tmp_path
):
    _, cand = example_ws
    toml = tomllib.loads(render_task_toml(CLICK, cand))
    assert toml["artifacts"] == ["/app/src"]

    class Cpp(ClickAdapter):
        artifact_paths = ["/app/src", "/app/include"]

    toml = tomllib.loads(render_task_toml(Cpp(), cand))
    assert toml["artifacts"] == ["/app/src", "/app/include"]

    own = ClickAdapter()
    own.templates_dir = tmp_path
    (tmp_path / "task.toml.j2").write_text("own = {{ artifact_paths | length }}\n")
    assert render_task_toml(own, cand) == "own = 1\n"
