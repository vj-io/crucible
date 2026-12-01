import enum

import click
from click.testing import CliRunner


def _ctx(show_default=True, **kwargs):
    return click.Context(click.Command("cli"), show_default=show_default, **kwargs)


def _description(arg, ctx=None):
    return arg.get_help_record(_ctx() if ctx is None else ctx)[1]


def _section(output):
    lines = output.splitlines()
    start = lines.index("Positional arguments:")
    end = lines.index("Options:")
    return [line for line in lines[start:end] if line]


def test_r1_help_record_appends_default():
    arg = click.Argument(["src"], default=".", help="Source path")
    assert arg.get_help_record(_ctx()) == ("[SRC]", "Source path  [default: .]")


def test_r1_help_page_row():
    @click.command(context_settings={"show_default": True})
    @click.argument("src", default=".", help="Source path")
    def cli(src):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    assert _section(result.output) == [
        "Positional arguments:",
        "  [SRC]  Source path  [default: .]",
    ]


def test_r1_required_argument_with_default():
    arg = click.Argument(["src"], required=True, default="x", help="Source path")
    assert _description(arg) == "Source path  [default: x]"


def test_r2_no_help_text():
    failures = []
    for help_text in (None, ""):
        arg = click.Argument(["src"], default="x", help=help_text)
        got = _description(arg)
        if got != "[default: x]":
            failures.append(f"help={help_text!r}: {got!r}")
    assert not failures, failures


def test_r2_deprecation_label_counts_as_help_text():
    arg = click.Argument(["src"], required=False, deprecated=True, default="x")
    assert _description(arg) == "(DEPRECATED)  [default: x]"


def test_r2_undocumented_argument_in_section():
    @click.command(context_settings={"show_default": True})
    @click.argument("src", help="Source path")
    @click.argument("dst", default="out")
    def cli(src, dst):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    assert _section(result.output) == [
        "Positional arguments:",
        "  SRC    Source path",
        "  [DST]  [default: out]",
    ]


def test_r3_only_true_enables():
    arg = click.Argument(["src"], default=".", help="Source path")
    expected = {
        None: "Source path",
        False: "Source path",
        True: "Source path  [default: .]",
    }
    failures = []
    for setting, want in expected.items():
        got = _description(arg, _ctx(show_default=setting))
        if got != want:
            failures.append(f"show_default={setting!r}: {got!r} != {want!r}")
    assert not failures, failures


def test_r3_setting_follows_parent_context():
    @click.group(context_settings={"show_default": True})
    def cli():
        pass

    @cli.command()
    @click.argument("src", default=".", help="Source path")
    def inherits(src):
        pass

    @cli.command(context_settings={"show_default": False})
    @click.argument("src", default=".", help="Source path")
    def overrides(src):
        pass

    runner = CliRunner()
    failures = []
    for name, want in (
        ("inherits", "  [SRC]  Source path  [default: .]"),
        ("overrides", "  [SRC]  Source path"),
    ):
        result = runner.invoke(cli, [name, "--help"])
        rows = _section(result.output)[1:]
        if rows != [want]:
            failures.append(f"{name}: {rows!r}")
    assert not failures, failures


def test_r4_default_map_takes_precedence():
    @click.command(context_settings={"show_default": True})
    @click.argument("src", default=".", help="Source path")
    def cli(src):
        pass

    result = CliRunner().invoke(
        cli, ["--help"], default_map={"src": "/srv"}
    )
    assert result.exit_code == 0, result.output
    assert "  [SRC]  Source path  [default: /srv]" in result.output.splitlines()


def test_r4_default_map_in_help_record():
    arg = click.Argument(["src"], default=".", help="Source path")
    ctx = _ctx(default_map={"src": "/srv"})
    assert _description(arg, ctx) == "Source path  [default: /srv]"


def test_r4_nothing_to_show():
    cases = [
        (click.Argument(["a"], help="h"), "h"),
        (click.Argument(["b"], required=False, help="h"), "h"),
        (click.Argument(["c"], default=None, help="h"), "h"),
        (click.Argument(["d"], nargs=-1, help="h"), "h"),
        (click.Argument(["e"], nargs=-1, default=(), help="h"), "h"),
        (click.Argument(["f"], nargs=-1, default=[], help="h"), "h"),
        (click.Argument(["g"], default="x", help="h"), "h  [default: x]"),
    ]
    failures = []
    for arg, want in cases:
        got = _description(arg)
        if got != want:
            failures.append(f"{arg.name}: {got!r} != {want!r}")
    assert not failures, failures


def test_r4_falsy_defaults_are_shown():
    cases = [
        (click.Argument(["n"], default=0, help="h"), "h  [default: 0]"),
        (click.Argument(["f"], default=0.0, help="h"), "h  [default: 0.0]"),
        (click.Argument(["b"], default=False, help="h"), "h  [default: False]"),
    ]
    failures = []
    for arg, want in cases:
        got = _description(arg)
        if got != want:
            failures.append(f"{arg.name}: {got!r} != {want!r}")
    assert not failures, failures


def test_r5_sequences_joined():
    cases = [
        (click.Argument(["p"], nargs=2, default=(1, 2)), "[default: 1, 2]"),
        (click.Argument(["t"], nargs=-1, default=("a", "b")), "[default: a, b]"),
        (click.Argument(["l"], nargs=-1, default=["x", "y"]), "[default: x, y]"),
        (click.Argument(["s"], nargs=-1, default=("only",)), "[default: only]"),
    ]
    failures = []
    for arg, want in cases:
        got = _description(arg)
        if got != want:
            failures.append(f"{arg.name}: {got!r} != {want!r}")
    assert not failures, failures


def test_r5_enum_member_name():
    class Color(enum.Enum):
        RED = "crimson"
        BLUE = "navy"

    arg = click.Argument(["color"], type=click.Choice(Color), default=Color.BLUE)
    assert _description(arg) == "[default: BLUE]"


def test_r5_function_is_dynamic_and_not_called():
    calls = []

    def compute():
        calls.append(1)
        return "computed"

    failures = []
    for default in (compute, lambda: calls.append(1)):
        got = _description(click.Argument(["src"], default=default, help="h"))
        if got != "h  [default: (dynamic)]":
            failures.append(repr(got))
    assert not failures, failures
    assert calls == []


def test_r5_callable_object_uses_str():
    class Value:
        def __call__(self):
            return 42

        def __str__(self):
            return "special value"

    arg = click.Argument(["src"], default=Value())
    assert _description(arg) == "[default: special value]"


def test_r5_empty_string_is_quoted():
    arg = click.Argument(["name"], default="", help="The name")
    assert _description(arg) == 'The name  [default: ""]'


def test_r5_other_values_use_str():
    cases = [
        (click.Argument(["f"], default=1.5), "[default: 1.5]"),
        (click.Argument(["s"], default="out.txt"), "[default: out.txt]"),
        (click.Argument(["w"], default="a b"), "[default: a b]"),
    ]
    failures = []
    for arg, want in cases:
        got = _description(arg)
        if got != want:
            failures.append(f"{arg.name}: {got!r} != {want!r}")
    assert not failures, failures
