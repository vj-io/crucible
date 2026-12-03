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


# ----------------------------------------------------- protocol and stubs


def test_click_implements_every_member_with_the_protocol_signature():
    assert len(MEMBERS) >= 40 and BASELINE <= set(MEMBERS)  # the protocol was read
    assert [m for m in MEMBERS if not hasattr(CLICK, m)] == []
    for m in _methods():
        want = list(inspect.signature(getattr(RepoAdapter, m)).parameters)
        assert list(inspect.signature(getattr(ClickAdapter, m)).parameters) == want, m


@pytest.mark.parametrize("name", ["zod", "jsoncpp"])
def test_baseline_only_adapter_stubs_every_later_hook(name):
    a = get_adapter(name)
    for m in sorted(BASELINE):
        getattr(a, m)  # the baseline stage needs these: they must not raise
    stubs = [m for m in MEMBERS if m not in BASELINE]
    assert len(stubs) >= 20
    for m in stubs:
        with pytest.raises(NotImplementedError, match="^baseline stage only$"):
            attr = getattr(a, m)
            if callable(attr):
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


def test_click_source_knowledge_hooks():
    assert CLICK.foreign_imports("import requests") == ["requests"]
    assert CLICK.foreign_imports("import os, click.types as t") == []
    assert CLICK.foreign_imports("from . import core") == []
    assert CLICK.private_names("    def _split(self):") == ["_split"]
    assert CLICK.private_names("    def __init__(self):") == []
    names = CLICK.defined_names(CLICK.base_commit)
    assert {"Option", "Context", "echo"} <= names and "ByteSize" not in names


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
