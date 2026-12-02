import decimal
import json
import pathlib
import re

import click.shell_completion
from click.core import Command
from click.core import Group
from click.core import Option
from click.shell_completion import CompletionItem
from click.shell_completion import get_completion_class
from click.shell_completion import ShellComplete
from click.types import Path


def _nu(cli=None):
    cli = cli or Command("foo-bar")
    return click.shell_completion.NushellComplete(
        cli, {}, "foo-bar", "_FOO_BAR_COMPLETE"
    )


def _cli():
    return Group(
        "foo-bar",
        commands=[
            Command("a"),
            Command("b", help="bee"),
            Group("g", commands=[Command("x"), Command("y", help="why")]),
            Command("f", params=[Option(["-p"], type=Path())]),
        ],
    )


def test_r1_class_is_shell_complete_subclass():
    cls = click.shell_completion.NushellComplete
    assert isinstance(cls, type)
    assert issubclass(cls, ShellComplete)


def test_r1_name_is_nu():
    assert click.shell_completion.NushellComplete.name == "nu"


def test_r2_registered_under_nu():
    assert get_completion_class("nu") is click.shell_completion.NushellComplete


def test_r3_source_script(runner):
    result = runner.invoke(_cli(), env={"_FOO_BAR_COMPLETE": "nu_source"})
    assert result.exit_code == 0, result.output
    out = result.output
    failures = [
        text
        for text in ("foo-bar", "_FOO_BAR_COMPLETE", "nu_complete", "COMP_WORDS")
        if text not in out
    ]
    assert not failures, f"missing from source script: {failures}\n{out}"
    assert "%(" not in out, out


def test_r3_guard_and_json_spans(runner):
    result = runner.invoke(_cli(), env={"_FOO_BAR_COMPLETE": "nu_source"})
    assert result.exit_code == 0, result.output
    out = result.output
    failures = [text for text in ('"foo-bar"', "to json") if text not in out]
    assert not failures, f"missing from source script: {failures}\n{out}"


def test_r3_registers_completer_for_all_spans(runner):
    result = runner.invoke(_cli(), env={"_FOO_BAR_COMPLETE": "nu_source"})
    assert result.exit_code == 0, result.output
    out = result.output
    patterns = {
        "completer assigned": (
            r"\$env\.config\.completions\.external\.completer\s*=(?!=)"
        ),
        "first span compared": (
            r'(\(\s*\$\w+\s*\|\s*first\s*\)|\$\w+\.0)\s*==\s*"foo-bar"'
        ),
        "program run": r'\^foo-bar(?![\w-])|run-external\s+"foo-bar"',
        "all spans to json": (
            r"COMP_WORDS[\"']?\s*[:=]\s*\(\s*\$\w+\s*\|\s*to json\b"
        ),
    }
    failures = [name for name, p in patterns.items() if not re.search(p, out)]
    assert not failures, f"source script lacks: {failures}\n{out}"


def test_r3_enables_external_completions(runner):
    result = runner.invoke(_cli(), env={"_FOO_BAR_COMPLETE": "nu_source"})
    assert result.exit_code == 0, result.output
    out = result.output
    enable = r"\$env\.config\.completions\.external\.enable\s*=\s*true\b"
    assert re.search(enable, out), out
    assert not re.search(r"\benable\s*[:=]\s*false\b", out), out


def test_r3_program_run_when_first_span_matches(runner):
    result = runner.invoke(_cli(), env={"_FOO_BAR_COMPLETE": "nu_source"})
    assert result.exit_code == 0, result.output
    out = result.output
    # The program run must follow the comparison with no else in between,
    # so it is in the block taken when the first span is the program name.
    pattern = (
        r'(\(\s*\$\w+\s*\|\s*first\s*\)|\$\w+\.0)\s*==\s*"foo-bar"'
        r"(?:(?!\belse\b).)*?"
        r'(\^foo-bar(?![\w-])|run-external\s+"foo-bar")'
    )
    assert re.search(pattern, out, re.DOTALL), out


def test_r3_comp_words_is_spans_parameter(runner):
    result = runner.invoke(_cli(), env={"_FOO_BAR_COMPLETE": "nu_source"})
    assert result.exit_code == 0, result.output
    out = result.output
    params = set(re.findall(r"\{\s*\|\s*(\w+)", out))
    found = [
        p
        for p in params
        if re.search(rf"COMP_WORDS[\"']?\s*[:=]\s*\(\s*\${p}\s*\|\s*to json\b", out)
    ]
    assert found, f"COMP_WORDS is not a closure parameter piped into to json\n{out}"


def test_r4_completion_args(monkeypatch):
    cases = [
        (["foo-bar", ""], [], ""),
        (["foo-bar", "a"], [], "a"),
        (["foo-bar", "g", ""], ["g"], ""),
        (["foo-bar", "g", "-"], ["g"], "-"),
        (["foo-bar", "f", "-p", ""], ["f", "-p"], ""),
        (["foo-bar", "a b", "c d"], ["a b"], "c d"),
        (["foo-bar", "--opt=1", "x=y"], ["--opt=1"], "x=y"),
        (["foo-bar", "", "x"], [""], "x"),
        (["./foo-bar", "g", ""], ["g"], ""),
        (["foo-bar", " x ", " y "], [" x "], " y "),
        (["foo-bar", '"a"', "'b'"], ['"a"'], "'b'"),
        (["fb", "g", ""], ["g"], ""),
        (["foo-bar", "~", "~/d"], ["~"], "~/d"),
        (["foo-bar", "a\n", "b\r\n"], ["a\n"], "b\r\n"),
        (["foo-bar", "a\\ b", "C:\\dir"], ["a\\ b"], "C:\\dir"),
        (["foo-bar", "a\r", "b\r"], ["a\r"], "b\r"),
        (["foo-bar", "--opt=1", "--name=va"], ["--opt=1"], "--name=va"),
        (["foo-bar", "a", '"my fi'], ["a"], '"my fi'),
        (["foo-bar", "a", "'my fi"], ["a"], "'my fi"),
    ]
    failures = []
    for words, args, incomplete in cases:
        monkeypatch.setenv("COMP_WORDS", json.dumps(words))
        monkeypatch.delenv("COMP_CWORD", raising=False)
        got = _nu().get_completion_args()
        if not (
            isinstance(got, tuple)
            and len(got) == 2
            and isinstance(got[0], list)
            and got[0] == args
            and got[1] == incomplete
        ):
            failures.append((words, got, (args, incomplete)))
    assert not failures, failures


def test_r4_fewer_than_two_words(monkeypatch):
    failures = []
    for words in ([], ["foo-bar"]):
        monkeypatch.setenv("COMP_WORDS", json.dumps(words))
        got = _nu().get_completion_args()
        if not (type(got) is tuple and got == ([], "")):
            failures.append((words, got))
    assert not failures, failures


def test_r4_env_references_not_expanded(monkeypatch):
    monkeypatch.setenv("NU_TEST_VAR", "expanded")
    monkeypatch.setenv(
        "COMP_WORDS", json.dumps(["foo-bar", "$NU_TEST_VAR", "${NU_TEST_VAR}/d"])
    )
    assert _nu().get_completion_args() == (["$NU_TEST_VAR"], "${NU_TEST_VAR}/d")
    monkeypatch.setenv("COMP_WORDS", json.dumps(["foo-bar", "$NU_TEST_VAR"]))
    assert _nu().get_completion_args() == ([], "$NU_TEST_VAR")


def test_r4_ignores_comp_cword(monkeypatch):
    monkeypatch.setenv("COMP_WORDS", json.dumps(["foo-bar", "g", "x", ""]))
    monkeypatch.setenv("COMP_CWORD", "1")
    assert _nu().get_completion_args() == (["g", "x"], "")


def test_r5_record_keys():
    cases = [
        (CompletionItem("a"), {"value": "a", "type": "plain"}),
        (
            CompletionItem("b", help="bee"),
            {"value": "b", "type": "plain", "description": "bee"},
        ),
        (CompletionItem("dir", type="dir"), {"value": "dir", "type": "dir"}),
        (
            CompletionItem("ab", type="file", help="a file"),
            {"value": "ab", "type": "file", "description": "a file"},
        ),
        (CompletionItem("c", type="custom"), {"value": "c", "type": "custom"}),
        (CompletionItem("m", type="MyType"), {"value": "m", "type": "MyType"}),
        (CompletionItem("e", type=""), {"value": "e", "type": ""}),
        (
            CompletionItem("s", help=" "),
            {"value": "s", "type": "plain", "description": " "},
        ),
        (
            CompletionItem("p", help="  padded  "),
            {"value": "p", "type": "plain", "description": "  padded  "},
        ),
    ]
    failures = []
    for item, expect in cases:
        out = _nu().format_completion(item)
        if not isinstance(out, str):
            failures.append((item.value, out))
            continue
        try:
            got = json.loads(out)
        except ValueError:
            failures.append((item.value, out))
            continue
        if got != expect:
            failures.append((item.value, got, expect))
    assert not failures, failures


def test_r5_description_omitted_without_help():
    failures = []
    for help_ in (None, ""):
        got = json.loads(_nu().format_completion(CompletionItem("a", help=help_)))
        if got != {"value": "a", "type": "plain"}:
            failures.append((help_, got))
    assert not failures, failures


def test_r5_value_converted_to_string():
    failures = []
    for value, expect in (
        (3, "3"),
        (1.5, "1.5"),
        (True, "True"),
        (None, "None"),
        (pathlib.PurePosixPath("a/b"), "a/b"),
        (decimal.Decimal("1.5"), "1.5"),
        (b"ab", "b'ab'"),
    ):
        got = json.loads(_nu().format_completion(CompletionItem(value)))
        if got.get("value") != expect:
            failures.append((value, got))
    assert not failures, failures


def test_r5_special_characters_on_one_line():
    cases = [
        CompletionItem('say "hi"', help="back\\slash"),
        CompletionItem("tab\there", help="first\nsecond\r\nthird"),
        CompletionItem("café", help="naïve → ok"),
        CompletionItem("{,}", help='[1, "x"]'),
        CompletionItem("line1\nline2\r\n", help="h"),
        CompletionItem("C:\\dir\\f", help="a\tb"),
        CompletionItem("long", help="a long help text " * 10),
        CompletionItem("longer", help="x" * 5000),
        CompletionItem("doc", help="ends with a newline\n"),
        CompletionItem("nl", help="\n"),
    ]
    failures = []
    for item in cases:
        out = _nu().format_completion(item)
        if "\n" in out or "\r" in out:
            failures.append(("multi-line", out))
            continue
        got = json.loads(out)
        expect = {"value": item.value, "type": "plain", "description": item.help}
        if got != expect:
            failures.append((got, expect))
    assert not failures, failures


def test_r6_complete_full_flow(runner):
    cases = [
        (
            ["foo-bar", ""],
            [
                {"value": "a", "type": "plain"},
                {"value": "b", "type": "plain", "description": "bee"},
                {"value": "f", "type": "plain"},
                {"value": "g", "type": "plain"},
            ],
        ),
        (["foo-bar", "b"], [{"value": "b", "type": "plain", "description": "bee"}]),
        (
            ["foo-bar", "g", ""],
            [
                {"value": "x", "type": "plain"},
                {"value": "y", "type": "plain", "description": "why"},
            ],
        ),
        (["foo-bar", "f", "-p", "ab"], [{"value": "ab", "type": "file"}]),
    ]
    failures = []
    for words, expect in cases:
        result = runner.invoke(
            _cli(),
            env={"_FOO_BAR_COMPLETE": "nu_complete", "COMP_WORDS": json.dumps(words)},
        )
        if result.exit_code != 0:
            failures.append((words, result.exit_code, result.output))
            continue
        try:
            got = json.loads(result.output)
        except ValueError:
            failures.append((words, result.output))
            continue
        if got != expect:
            failures.append((words, got, expect))
    assert not failures, failures


def test_r6_no_completions_is_empty_array(runner):
    result = runner.invoke(
        _cli(),
        env={
            "_FOO_BAR_COMPLETE": "nu_complete",
            "COMP_WORDS": json.dumps(["foo-bar", "zzz"]),
        },
    )
    assert result.exit_code == 0, result.output
    assert result.output == "[]\n", repr(result.output)


def test_r6_output_ends_with_one_newline(runner):
    result = runner.invoke(
        _cli(),
        env={
            "_FOO_BAR_COMPLETE": "nu_complete",
            "COMP_WORDS": json.dumps(["foo-bar", ""]),
        },
    )
    assert result.exit_code == 0, result.output
    out = result.output
    assert out.endswith("]\n") and not out.endswith("\n\n"), repr(out)


def test_r6_complete_method_returns_array(monkeypatch):
    monkeypatch.setenv("COMP_WORDS", json.dumps(["foo-bar", "g", ""]))
    out = _nu(_cli()).complete()
    assert isinstance(out, str)
    assert json.loads(out) == [
        {"value": "x", "type": "plain"},
        {"value": "y", "type": "plain", "description": "why"},
    ]


def test_r6_complete_method_no_completions(monkeypatch):
    monkeypatch.setenv("COMP_WORDS", json.dumps(["foo-bar", "zzz"]))
    assert _nu(_cli()).complete() == "[]"


def test_r6_keeps_order_and_duplicates(monkeypatch):
    cli = Command(
        "foo-bar",
        params=[Option(["-c"], shell_complete=lambda ctx, p, i: ["z", "a", "z"])],
    )
    monkeypatch.setenv("COMP_WORDS", json.dumps(["foo-bar", "-c", ""]))
    assert json.loads(_nu(cli).complete()) == [
        {"value": "z", "type": "plain"},
        {"value": "a", "type": "plain"},
        {"value": "z", "type": "plain"},
    ]


def test_r6_keeps_every_custom_completion(monkeypatch):
    values = ["z", "z", "a", "", "z"]
    cli = Command(
        "foo-bar",
        params=[Option(["-c"], shell_complete=lambda ctx, p, i: values)],
    )
    monkeypatch.setenv("COMP_WORDS", json.dumps(["foo-bar", "-c", "q"]))
    assert json.loads(_nu(cli).complete()) == [
        {"value": v, "type": "plain"} for v in values
    ]


def test_r6_keeps_more_than_100_completions(monkeypatch):
    values = [f"v{i}" for i in range(250)]
    cli = Command(
        "foo-bar",
        params=[Option(["-c"], shell_complete=lambda ctx, p, i: values)],
    )
    monkeypatch.setenv("COMP_WORDS", json.dumps(["foo-bar", "-c", ""]))
    assert json.loads(_nu(cli).complete()) == [
        {"value": v, "type": "plain"} for v in values
    ]


def test_r6_keeps_values_with_newlines(monkeypatch):
    values = ["a\nb", "c", "d\r\ne", "f\n"]
    cli = Command(
        "foo-bar",
        params=[Option(["-c"], shell_complete=lambda ctx, p, i: values)],
    )
    monkeypatch.setenv("COMP_WORDS", json.dumps(["foo-bar", "-c", ""]))
    assert json.loads(_nu(cli).complete()) == [
        {"value": v, "type": "plain"} for v in values
    ]
