import array
import collections
import decimal
import enum
import functools
import os
import pathlib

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


def test_r2_default_alone_does_not_add_section():
    @click.command()
    @click.argument("src", default=".")
    def cli(src):
        pass

    ctx = click.Context(cli, show_default=True)
    assert cli.params[0].get_help_record(ctx) == ("[SRC]", "[default: .]")
    assert "Positional arguments:" not in cli.get_help(ctx)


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


def test_r4_default_map_without_default_argument():
    arg = click.Argument(["src"], help="Source path")
    ctx = _ctx(default_map={"src": "/srv"})
    assert _description(arg, ctx) == "Source path  [default: /srv]"


def test_r4_falsy_default_map_entries_are_used():
    cases = [
        (0, "h  [default: 0]"),
        ("", 'h  [default: ""]'),
        (False, "h  [default: False]"),
    ]
    failures = []
    for entry, want in cases:
        arg = click.Argument(["src"], default=".", help="h")
        got = _description(arg, _ctx(default_map={"src": entry}))
        if got != want:
            failures.append(f"{entry!r}: {got!r} != {want!r}")
    assert not failures, failures


def test_r4_nested_default_map_for_subcommand():
    @click.group(context_settings={"show_default": True})
    def cli():
        pass

    @cli.command()
    @click.argument("src", default=".", help="Source path")
    def sub(src):
        pass

    result = CliRunner().invoke(
        cli, ["sub", "--help"], default_map={"sub": {"src": "/srv"}}
    )
    assert result.exit_code == 0, result.output
    assert _section(result.output) == [
        "Positional arguments:",
        "  [SRC]  Source path  [default: /srv]",
    ]


def test_r4_nothing_to_show():
    cases = [
        (click.Argument(["a"], help="h"), "h"),
        (click.Argument(["b"], required=False, help="h"), "h"),
        (click.Argument(["c"], default=None, help="h"), "h"),
        (click.Argument(["d"], nargs=-1, help="h"), "h"),
        (click.Argument(["e"], nargs=-1, default=(), help="h"), "h"),
        (click.Argument(["f"], nargs=-1, default=[], help="h"), "h"),
        (click.Argument(["i"], nargs=-1, default=("",), help="h"), "h"),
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
        (
            click.Argument(["d"], default=decimal.Decimal("0"), help="h"),
            "h  [default: 0]",
        ),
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


def test_r5_int_enum_member_name():
    class Level(enum.IntEnum):
        LOW = 1
        HIGH = 2

        def __str__(self):
            return str(self.value)

    arg = click.Argument(["level"], type=click.Choice(Level), default=Level.HIGH)
    assert _description(arg) == "[default: HIGH]"


def test_r5_sequence_items_use_str():
    class Color(enum.Enum):
        RED = "crimson"
        BLUE = "navy"

    arg = click.Argument(
        ["colors"],
        nargs=-1,
        type=click.Choice(Color),
        default=(Color.RED, Color.BLUE),
    )
    assert _description(arg) == "[default: Color.RED, Color.BLUE]"


def test_r5_other_iterables_use_str():
    cases = [
        (click.Argument(["r"], default=range(3)), "[default: range(0, 3)]"),
        (click.Argument(["m"], default={"k": "v"}), "[default: {'k': 'v'}]"),
    ]
    failures = []
    for arg, want in cases:
        got = _description(arg)
        if got != want:
            failures.append(f"{arg.name}: {got!r} != {want!r}")
    assert not failures, failures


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


def test_r5_default_map_function_is_dynamic_and_not_called():
    calls = []

    def compute():
        calls.append(1)
        return "computed"

    arg = click.Argument(["src"], default=".", help="h")
    got = _description(arg, _ctx(default_map={"src": compute}))
    assert got == "h  [default: (dynamic)]"
    assert calls == []


def test_r5_builtin_function_uses_str():
    arg = click.Argument(["src"], default=os.getcwd)
    assert _description(arg) == f"[default: {os.getcwd}]"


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
        (click.Argument(["b"], default=" "), "[default:  ]"),
    ]
    failures = []
    for arg, want in cases:
        got = _description(arg)
        if got != want:
            failures.append(f"{arg.name}: {got!r} != {want!r}")
    assert not failures, failures


def test_r3_subcommand_own_setting_without_group_setting():
    @click.group()
    def cli():
        pass

    @cli.command(context_settings={"show_default": True})
    @click.argument("src", default=".", help="Source path")
    def own(src):
        pass

    result = CliRunner().invoke(cli, ["own", "--help"])
    assert result.exit_code == 0, result.output
    assert _section(result.output) == [
        "Positional arguments:",
        "  [SRC]  Source path  [default: .]",
    ]


def test_r4_default_map_uses_argument_name():
    cases = [
        (click.Argument(["SRC"], default=".", help="h"), {"src": "/srv"}),
        (click.Argument(["src-path"], default=".", help="h"), {"src_path": "/srv"}),
    ]
    failures = []
    for arg, default_map in cases:
        got = _description(arg, _ctx(default_map=default_map))
        if got != "h  [default: /srv]":
            failures.append(f"{arg.name}: {got!r}")
    assert not failures, failures


def test_r4_none_default_map_entry_shows_nothing():
    arg = click.Argument(["src"], default=".", help="h")
    assert _description(arg) == "h  [default: .]"
    assert _description(arg, _ctx(default_map={"src": None})) == "h"


def test_r4_default_rendering_as_empty_string_shows_nothing():
    class Blank:
        def __str__(self):
            return ""

    cases = [
        (click.Argument(["a"], default=Blank(), help="h"), "h"),
        (click.Argument(["b"], nargs=-1, default=(Blank(),), help="h"), "h"),
        (click.Argument(["c"], default="x", help="h"), "h  [default: x]"),
    ]
    failures = []
    for arg, want in cases:
        got = _description(arg)
        if got != want:
            failures.append(f"{arg.name}: {got!r} != {want!r}")
    assert not failures, failures


def test_r4_sequences_of_falsy_items_are_shown():
    cases = [
        (click.Argument(["z"], nargs=-1, default=(0,)), "[default: 0]"),
        (
            click.Argument(["b"], nargs=-1, default=(False, False)),
            "[default: False, False]",
        ),
    ]
    failures = []
    for arg, want in cases:
        got = _description(arg)
        if got != want:
            failures.append(f"{arg.name}: {got!r} != {want!r}")
    assert not failures, failures


def test_r5_bound_method_uses_str():
    class Source:
        def path(self):
            return "computed"

        def __repr__(self):
            return "<Source>"

    method = Source().path
    arg = click.Argument(["src"], default=method)
    assert _description(arg) == f"[default: {method}]"


def test_r5_empty_bytes_uses_str():
    arg = click.Argument(["data"], default=b"")
    assert _description(arg) == "[default: b'']"


def test_r5_sequence_subclass_joined():
    Point = collections.namedtuple("Point", "x y")
    arg = click.Argument(["p"], nargs=2, default=Point(1, 2))
    assert _description(arg) == "[default: 1, 2]"


def test_r5_name_attribute_alone_is_not_an_enum():
    arg = click.Argument(["src"], default=pathlib.PurePosixPath("/srv/data"))
    assert _description(arg) == "[default: /srv/data]"


def test_r5_sets_use_str():
    cases = [
        (click.Argument(["s"], default={"a"}), "[default: {'a'}]"),
        (
            click.Argument(["f"], default=frozenset({"a"})),
            "[default: frozenset({'a'})]",
        ),
    ]
    failures = []
    for arg, want in cases:
        got = _description(arg)
        if got != want:
            failures.append(f"{arg.name}: {got!r} != {want!r}")
    assert not failures, failures


def test_r5_str_enum_member_name():
    class Mode(str, enum.Enum):
        FAST = "quick"

    arg = click.Argument(["mode"], type=click.Choice(Mode), default=Mode.FAST)
    assert _description(arg) == "[default: FAST]"


def test_r3_default_map_entry_needs_setting():
    expected = {None: "h", False: "h", True: "h  [default: /srv]"}
    failures = []
    for setting, want in expected.items():
        for arg in (
            click.Argument(["src"], default=".", help="h"),
            click.Argument(["src"], help="h"),
        ):
            ctx = _ctx(show_default=setting, default_map={"src": "/srv"})
            got = _description(arg, ctx)
            if got != want:
                failures.append(f"show_default={setting!r}: {got!r} != {want!r}")
    assert not failures, failures


def test_r4_joined_blank_items_are_shown():
    arg = click.Argument(["src"], nargs=-1, default=("", ""), help="h")
    assert _description(arg) == "h  [default: , ]"


def test_r4_default_map_entry_rendering_empty_shows_nothing():
    cases = [
        ([], "h"),
        ((), "h"),
        (("",), "h"),
        (("a",), "h  [default: a]"),
    ]
    failures = []
    for entry, want in cases:
        arg = click.Argument(["src"], nargs=-1, default=("x",), help="h")
        got = _description(arg, _ctx(default_map={"src": entry}))
        if got != want:
            failures.append(f"{entry!r}: {got!r} != {want!r}")
    assert not failures, failures


def test_r4_empty_non_sequence_values_are_shown():
    cases = [
        ({}, "[default: {}]"),
        (set(), "[default: set()]"),
        (frozenset(), "[default: frozenset()]"),
        (range(0), "[default: range(0, 0)]"),
    ]
    failures = []
    for default, want in cases:
        got = _description(click.Argument(["src"], default=default))
        if got != want:
            failures.append(f"{default!r}: {got!r} != {want!r}")
    assert not failures, failures


def test_r4_none_text_is_shown():
    class NoneText:
        def __str__(self):
            return "None"

    failures = []
    for default in ("None", NoneText()):
        got = _description(click.Argument(["src"], default=default))
        if got != "[default: None]":
            failures.append(f"{default!r}: {got!r}")
    assert not failures, failures


def test_r4_parent_default_map_not_searched():
    @click.group(context_settings={"show_default": True})
    def cli():
        pass

    @cli.command()
    @click.argument("src", default=".", help="Source path")
    def sub(src):
        pass

    result = CliRunner().invoke(cli, ["sub", "--help"], default_map={"src": "/top"})
    assert result.exit_code == 0, result.output
    assert _section(result.output) == [
        "Positional arguments:",
        "  [SRC]  Source path  [default: .]",
    ]


def test_r5_default_map_callable_objects_use_str():
    class Value:
        def __call__(self):
            return 42

        def __str__(self):
            return "special value"

    class Source:
        def path(self):
            return "computed"

        def __repr__(self):
            return "<Source>"

    method = Source().path
    cases = [
        (os.getcwd, f"h  [default: {os.getcwd}]"),
        (Value(), "h  [default: special value]"),
        (method, f"h  [default: {method}]"),
    ]
    failures = []
    for entry, want in cases:
        arg = click.Argument(["src"], default=".", help="h")
        got = _description(arg, _ctx(default_map={"src": entry}))
        if got != want:
            failures.append(f"{entry!r}: {got!r} != {want!r}")
    assert not failures, failures


def test_r5_empty_str_enum_member_name():
    class Mode(str, enum.Enum):
        NONE = ""
        FAST = "quick"

    arg = click.Argument(["mode"], default=Mode.NONE)
    assert _description(arg) == "[default: NONE]"


def test_r5_other_mutable_sequences_use_str():
    cases = [
        (collections.deque(["a", "b"]), "[default: deque(['a', 'b'])]"),
        (bytearray(b"ab"), "[default: bytearray(b'ab')]"),
        (array.array("i", [1, 2]), "[default: array('i', [1, 2])]"),
    ]
    failures = []
    for default, want in cases:
        got = _description(click.Argument(["src"], default=default))
        if got != want:
            failures.append(f"{default!r}: {got!r} != {want!r}")
    assert not failures, failures


def test_r5_partial_uses_str():
    default = functools.partial(int, "1")
    arg = click.Argument(["n"], default=default)
    assert _description(arg) == f"[default: {default}]"
