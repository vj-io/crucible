import enum

import click
from click.core import ParameterSource
from click.testing import CliRunner


def make_cli(*params, **context_settings):
    """A command that returns its values and their sources."""

    def callback(**kwargs):
        ctx = click.get_current_context()
        sources = {name: ctx.get_parameter_source(name) for name in kwargs}
        return kwargs, sources

    return click.Command(
        "cli", params=list(params), callback=callback, context_settings=context_settings
    )


def invoke(cli, args, **kwargs):
    result = CliRunner().invoke(
        cli, args, standalone_mode=False, catch_exceptions=False, **kwargs
    )
    return result.return_value


def outcome(func):
    """Run ``func`` and return ``(exception type name, message)``."""
    try:
        func()
    except Exception as e:
        return type(e).__name__, str(e)
    return None, None


class Name(str):
    """A str subclass, like an enum.StrEnum member."""


class Ref(str, enum.Enum):
    """Like enum.StrEnum (Python 3.11+): a str whose repr differs from str's."""

    DEST = "dest"


def recorder(calls):
    def record(ctx, param, value):
        calls.append(param.name)
        return value

    return record


# R1


def test_r1_classes_accept_default_from():
    opt = click.Option(["--dest"], default_from="src")
    arg = click.Argument(["dest"], required=False, default_from="src")
    plain = click.Option(["--other"])
    plain_arg = click.Argument(["other"])
    assert opt.default_from == "src"
    assert arg.default_from == "src"
    assert plain.default_from is None
    assert plain_arg.default_from is None


def test_r1_decorators_accept_default_from():
    @click.command()
    @click.option("--src")
    @click.option("--dest", default_from="src")
    @click.argument("target", required=False, default_from="src")
    def cli(src, dest, target):
        pass

    by_name = {param.name: param for param in cli.params}
    assert by_name["dest"].default_from == "src"
    assert by_name["target"].default_from == "src"
    assert by_name["src"].default_from is None


def test_r1_value_stored_unchanged():
    assert click.Option(["--dest"], default_from=" src ").default_from == " src "


def test_r1_str_subclass_stored_as_given():
    ref = Name("src")
    assert click.Option(["--dest"], default_from=ref).default_from is ref


def test_r1_other_parameters_keep_command_line_order():
    calls = []
    cli = make_cli(
        click.Option(["--x"], callback=recorder(calls)),
        click.Option(["--y"], callback=recorder(calls)),
        click.Option(["--src"]),
        click.Option(["--dest"], default_from="src"),
    )
    invoke(cli, ["--y", "1", "--x", "2"])
    assert calls == ["y", "x"]


def test_r1_other_parameters_keep_eager_first():
    calls = []
    cli = make_cli(
        click.Option(["--x"], callback=recorder(calls)),
        click.Option(["--e"], is_eager=True, callback=recorder(calls)),
        click.Option(["--src"]),
        click.Option(["--dest"], default_from="src"),
    )
    invoke(cli, ["--x", "1", "--e", "2"])
    assert calls == ["e", "x"]


def test_r1_repeated_option_keeps_first_position():
    calls = []
    cli = make_cli(
        click.Option(["--x"], callback=recorder(calls)),
        click.Option(["--y"], callback=recorder(calls)),
        click.Option(["--src"]),
        click.Option(["--dest"], default_from="src"),
    )
    invoke(cli, ["--x", "1", "--y", "2", "--x", "3"])
    assert calls == ["x", "y"]


# R2


def test_r2_takes_referenced_option_value():
    cli = make_cli(click.Option(["--src"]), click.Option(["--dest"], default_from="src"))
    values, _ = invoke(cli, ["--src", "a.txt"])
    assert values == {"src": "a.txt", "dest": "a.txt"}


def test_r2_referenced_value_from_any_source():
    cases = [
        (
            "envvar",
            [click.Option(["--src"], envvar="SRC_VAR")],
            {},
            {"SRC_VAR": "env.txt"},
            "env.txt",
        ),
        (
            "auto envvar",
            [click.Option(["--src"])],
            {"auto_envvar_prefix": "APP"},
            {"APP_SRC": "auto.txt"},
            "auto.txt",
        ),
        (
            "default_map",
            [click.Option(["--src"])],
            {"default_map": {"src": "map.txt"}},
            {},
            "map.txt",
        ),
        ("default", [click.Option(["--src"], default="def.txt")], {}, {}, "def.txt"),
        (
            "callable default",
            [click.Option(["--src"], default=lambda: "call.txt")],
            {},
            {},
            "call.txt",
        ),
    ]
    failures = []

    for label, src_params, settings, env, expected in cases:
        cli = make_cli(
            *src_params, click.Option(["--dest"], default_from="src"), **settings
        )
        values, _ = invoke(cli, [], env=env)

        if values["dest"] != expected:
            failures.append(f"{label}: got {values['dest']!r}, want {expected!r}")

    assert not failures, failures


def test_r2_uses_value_after_referenced_callback():
    cli = make_cli(
        click.Option(["--src"], callback=lambda ctx, param, value: value.upper()),
        click.Option(["--dest"], default_from="src"),
    )
    values, _ = invoke(cli, ["--src", "a.txt"])
    assert values["dest"] == "A.TXT"


def test_r2_prompted_reference():
    cli = make_cli(
        click.Option(["--src"], prompt=True),
        click.Option(["--dest"], default="own", default_from="src"),
    )
    values, _ = invoke(cli, [], input="p\n")
    assert values == {"src": "p", "dest": "p"}


def test_r2_argument_as_reference():
    cli = make_cli(click.Argument(["src"]), click.Option(["--dest"], default_from="src"))
    values, _ = invoke(cli, ["in.txt"])
    assert values == {"src": "in.txt", "dest": "in.txt"}


def test_r2_argument_as_dependent():
    cli = make_cli(
        click.Option(["--src"]),
        click.Argument(["dest"], required=False, default_from="src"),
    )
    failures = []

    for args, expected in [(["--src", "x"], "x"), (["--src", "x", "y"], "y")]:
        values, _ = invoke(cli, args)

        if values["dest"] != expected:
            failures.append(f"{args}: got {values['dest']!r}, want {expected!r}")

    assert not failures, failures


def test_r2_flag_follows_flag():
    cli = make_cli(
        click.Option(["--debug"], is_flag=True),
        click.Option(["--trace/--no-trace"], default_from="debug"),
    )
    failures = []

    for args, expected in [
        (["--debug"], True),
        (["--debug", "--no-trace"], False),
        ([], False),
    ]:
        values, _ = invoke(cli, args)

        if values["trace"] is not expected:
            failures.append(f"{args}: got {values['trace']!r}, want {expected!r}")

    assert not failures, failures


# R3


def test_r3_derived_value_source_is_default():
    cli = make_cli(click.Option(["--src"]), click.Option(["--dest"], default_from="src"))
    values, sources = invoke(cli, ["--src", "x"])
    assert values["dest"] == "x"
    assert sources["dest"] is ParameterSource.DEFAULT
    assert sources["src"] is ParameterSource.COMMANDLINE


def test_r3_source_is_default_whatever_the_reference_source():
    cases = [
        (
            "envvar",
            click.Option(["--src"], envvar="SRC_VAR"),
            {},
            {"SRC_VAR": "e"},
            ParameterSource.ENVIRONMENT,
        ),
        (
            "default_map",
            click.Option(["--src"]),
            {"default_map": {"src": "m"}},
            {},
            ParameterSource.DEFAULT_MAP,
        ),
        ("default", click.Option(["--src"], default="d"), {}, {}, ParameterSource.DEFAULT),
    ]
    failures = []

    for label, src, settings, env, src_source in cases:
        cli = make_cli(src, click.Option(["--dest"], default_from="src"), **settings)
        _, sources = invoke(cli, [], env=env)

        if sources["dest"] is not ParameterSource.DEFAULT:
            failures.append(f"{label}: dest source {sources['dest']!r}")

        if sources["src"] is not src_source:
            failures.append(f"{label}: src source {sources['src']!r}")

    assert not failures, failures


# R4


def test_r4_derived_value_beats_own_default():
    cli = make_cli(
        click.Option(["--src"]),
        click.Option(["--dest"], default="own", default_from="src"),
    )
    values, _ = invoke(cli, ["--src", "x"])
    assert values["dest"] == "x"


def test_r4_own_default_when_reference_is_none():
    cases = [
        ("plain default", {"default": "own"}, "own"),
        ("callable default", {"default": lambda: "called"}, "called"),
        ("no default", {}, None),
    ]
    failures = []

    for label, attrs, expected in cases:
        cli = make_cli(
            click.Option(["--src"]),
            click.Option(["--dest"], default_from="src", **attrs),
        )
        values, _ = invoke(cli, [])

        if values["dest"] != expected:
            failures.append(f"{label}: got {values['dest']!r}, want {expected!r}")

    assert not failures, failures


def test_r4_own_default_when_reference_final_value_is_none():
    cases = [
        ("explicit default None", click.Option(["--src"], default=None), []),
        (
            "callback returns None",
            click.Option(["--src"], callback=lambda ctx, param, value: None),
            ["--src", "x"],
        ),
    ]
    failures = []

    for label, src, args in cases:
        cli = make_cli(src, click.Option(["--dest"], default="own", default_from="src"))
        values, _ = invoke(cli, args)

        if values["dest"] != "own":
            failures.append(f"{label}: got {values['dest']!r}")

    assert not failures, failures


def test_r4_falsy_reference_values_are_used():
    cases = [
        (
            "zero",
            click.Option(["--src"], type=int),
            click.Option(["--dest"], type=int, default=9, default_from="src"),
            ["--src", "0"],
            0,
        ),
        (
            "empty string",
            click.Option(["--src"]),
            click.Option(["--dest"], default="own", default_from="src"),
            ["--src", ""],
            "",
        ),
        (
            "false flag",
            click.Option(["--src"], is_flag=True),
            click.Option(["--dest/--no-dest"], default=True, default_from="src"),
            [],
            False,
        ),
        (
            "empty multiple",
            click.Option(["--src"], multiple=True),
            click.Option(
                ["--dest"], multiple=True, default=("own",), default_from="src"
            ),
            [],
            (),
        ),
    ]
    failures = []

    for label, src, dest, args, expected in cases:
        values, _ = invoke(make_cli(src, dest), args)

        if values["dest"] != expected or type(values["dest"]) is not type(expected):
            failures.append(f"{label}: got {values['dest']!r}, want {expected!r}")

    assert not failures, failures


def test_r4_any_falsy_reference_value_is_used():
    failures = []

    for empty in ([], {}, set()):
        cli = make_cli(
            click.Option(["--src"], callback=lambda ctx, param, value, e=empty: e),
            click.Option(
                ["--dest"], type=click.UNPROCESSED, default="own", default_from="src"
            ),
        )
        values, _ = invoke(cli, ["--src", "x"])

        if values["dest"] != empty or type(values["dest"]) is not type(empty):
            failures.append(f"{empty!r}: got {values['dest']!r}")

    assert not failures, failures


def test_r4_required_dependent():
    cli = make_cli(
        click.Option(["--src"]),
        click.Option(["--dest"], required=True, default_from="src"),
    )
    runner = CliRunner()
    missing = runner.invoke(cli, [])
    assert missing.exit_code == 2, missing.output
    assert "Missing option '--dest'" in missing.output
    given = runner.invoke(cli, ["--src", "x"], standalone_mode=False)
    assert given.exception is None, given.exception
    assert given.return_value[0]["dest"] == "x"


def test_r4_argument_without_default_is_required():
    cli = make_cli(click.Option(["--src"]), click.Argument(["dest"], default_from="src"))
    runner = CliRunner()
    missing = runner.invoke(cli, [])
    assert missing.exit_code == 2, missing.output
    assert "Missing argument 'DEST'" in missing.output
    given = runner.invoke(cli, ["--src", "x"], standalone_mode=False)
    assert given.exception is None, given.exception
    assert given.return_value[0]["dest"] == "x"


# R5


def test_r5_command_line_wins():
    cli = make_cli(click.Option(["--src"]), click.Option(["--dest"], default_from="src"))
    failures = []

    for args in (["--src", "x", "--dest", "y"], ["--dest", "y", "--src", "x"]):
        values, sources = invoke(cli, args)

        if values["dest"] != "y" or sources["dest"] is not ParameterSource.COMMANDLINE:
            failures.append(f"{args}: got {values['dest']!r} from {sources['dest']!r}")

    assert not failures, failures


def test_r5_envvar_wins():
    cli = make_cli(
        click.Option(["--src"]),
        click.Option(["--dest"], envvar="DEST_VAR", default_from="src"),
    )
    values, sources = invoke(cli, ["--src", "x"], env={"DEST_VAR": "e"})
    assert values["dest"] == "e"
    assert sources["dest"] is ParameterSource.ENVIRONMENT


def test_r5_auto_envvar_wins():
    cli = make_cli(
        click.Option(["--src"]),
        click.Option(["--dest"], default_from="src"),
        auto_envvar_prefix="APP",
    )
    values, sources = invoke(cli, ["--src", "x"], env={"APP_DEST": "auto"})
    assert values["dest"] == "auto"
    assert sources["dest"] is ParameterSource.ENVIRONMENT


def test_r5_default_map_wins():
    cli = make_cli(
        click.Option(["--src"]),
        click.Option(["--dest"], default_from="src"),
        default_map={"dest": "m"},
    )
    values, sources = invoke(cli, ["--src", "x"])
    assert values["dest"] == "m"
    assert sources["dest"] is ParameterSource.DEFAULT_MAP


def test_r5_default_map_is_prompt_default():
    cli = make_cli(
        click.Option(["--src"]),
        click.Option(["--dest"], prompt=True, default_from="src"),
        default_map={"dest": "m"},
    )
    result = CliRunner().invoke(cli, ["--src", "x"], input="\n", standalone_mode=False)
    assert result.exception is None, result.exception
    assert "Dest [m]:" in result.output
    assert result.return_value[0]["dest"] == "m"


def test_r5_default_map_none_entry_is_prompt_default():
    cli = make_cli(
        click.Option(["--src"]),
        click.Option(["--dest"], prompt=True, default_from="src"),
        default_map={"dest": None},
    )
    result = CliRunner().invoke(
        cli, ["--src", "x"], input="typed\n", standalone_mode=False
    )
    assert result.exception is None, result.exception
    assert "Dest: " in result.output, result.output
    assert "[x]" not in result.output, result.output
    assert result.return_value[0]["dest"] == "typed"


# R6


def test_r6_converted_by_own_type():
    cases = [
        ("int to str", int, str, ["--src", "5"], "5"),
        ("str to int", str, int, ["--src", "7"], 7),
        ("int to float", int, float, ["--src", "3"], 3.0),
    ]
    failures = []

    for label, src_type, dest_type, args, expected in cases:
        cli = make_cli(
            click.Option(["--src"], type=src_type),
            click.Option(["--dest"], type=dest_type, default_from="src"),
        )
        values, _ = invoke(cli, args)
        got = values["dest"]

        if got != expected or type(got) is not type(expected):
            failures.append(f"{label}: got {got!r}, want {expected!r}")

    assert not failures, failures


def test_r6_invalid_for_own_type():
    failures = []

    for attrs in ({}, {"default": 1}):
        cli = make_cli(
            click.Option(["--src"], type=click.IntRange(0, 10)),
            click.Option(
                ["--dest"], type=click.IntRange(0, 5), default_from="src", **attrs
            ),
        )
        result = CliRunner().invoke(cli, ["--src", "7"])

        if result.exit_code != 2 or "Invalid value for '--dest'" not in result.output:
            failures.append(f"{attrs}: {result.exit_code} {result.output!r}")

    assert not failures, failures


def test_r6_own_callback_receives_derived_value():
    received = []

    def dest_callback(ctx, param, value):
        received.append(value)
        return f"<{value}>"

    cli = make_cli(
        click.Option(["--src"]),
        click.Option(["--dest"], callback=dest_callback, default_from="src"),
    )
    values, _ = invoke(cli, ["--src", "x"])
    assert received == ["x"]
    assert values["dest"] == "<x>"


def test_r6_multiple_dependent_converts_like_a_default():
    items = make_cli(
        click.Option(["--src"], multiple=True),
        click.Option(["--dest"], type=int, multiple=True, default_from="src"),
    )
    values, _ = invoke(items, ["--src", "1", "--src", "2"])
    assert values["dest"] == (1, 2)

    single = make_cli(
        click.Option(["--src"]),
        click.Option(["--dest"], multiple=True, default_from="src"),
    )
    result = CliRunner().invoke(single, ["--src", "x"])
    assert result.exit_code == 2, result.output
    assert "Invalid value for '--dest'" in result.output


def test_r6_multiple_dependent_converts_list():
    cli = make_cli(
        click.Option(
            ["--src"], multiple=True, callback=lambda ctx, param, value: list(value)
        ),
        click.Option(["--dest"], type=int, multiple=True, default_from="src"),
    )
    values, _ = invoke(cli, ["--src", "1", "--src", "2"])
    assert values["dest"] == (1, 2)


def test_r6_multiple_dependent_rejects_non_iterable():
    cli = make_cli(
        click.Option(["--src"], type=int),
        click.Option(["--dest"], multiple=True, default_from="src"),
    )
    result = CliRunner().invoke(cli, ["--src", "5"])
    assert result.exit_code == 2, result.output
    assert "Invalid value for '--dest'" in result.output


def test_r6_bool_flag_uses_own_conversion():
    cli = make_cli(
        click.Option(["--src"]),
        click.Option(["--trace/--no-trace"], default_from="src"),
    )
    failures = []

    for args, expected in [(["--src", "no"], False), (["--src", "0"], False)]:
        values, _ = invoke(cli, args)

        if values["trace"] is not expected:
            failures.append(f"{args}: got {values['trace']!r}, want {expected!r}")

    assert not failures, failures
    result = CliRunner().invoke(cli, ["--src", "maybe"])
    assert result.exit_code == 2, result.output
    assert "Invalid value for '--trace'" in result.output


# R7


def test_r7_dependent_declared_first():
    cli = make_cli(
        click.Option(["--dest"], default_from="src"),
        click.Option(["--n"]),
        click.Option(["--src"]),
    )
    failures = []

    for args in (["--src", "x", "--n", "1"], ["--n", "1", "--src", "x"]):
        values, _ = invoke(cli, args)

        if values["dest"] != "x":
            failures.append(f"{args}: got {values['dest']!r}")

    assert not failures, failures


def test_r7_dependent_declared_first_reference_not_on_command_line():
    cases = [
        ("default", click.Option(["--src"], default="d"), {}, "d"),
        ("envvar", click.Option(["--src"], envvar="SRC_VAR"), {"SRC_VAR": "e"}, "e"),
    ]
    failures = []

    for label, src, env, expected in cases:
        cli = make_cli(click.Option(["--dest"], default_from="src"), src)
        values, _ = invoke(cli, [], env=env)

        if values["dest"] != expected:
            failures.append(f"{label}: got {values['dest']!r}, want {expected!r}")

    assert not failures, failures


def test_r7_dependent_declared_before_argument():
    cli = make_cli(click.Option(["--dest"], default_from="src"), click.Argument(["src"]))
    values, _ = invoke(cli, ["in.txt"])
    assert values["dest"] == "in.txt"


def test_r7_chain():
    cli = make_cli(
        click.Option(["--a"], default_from="b"),
        click.Option(["--b"], default_from="c"),
        click.Option(["--c"]),
    )
    cases = [
        (["--c", "v"], {"a": "v", "b": "v", "c": "v"}),
        (["--b", "w"], {"a": "w", "b": "w", "c": None}),
        (["--a", "u", "--c", "v"], {"a": "u", "b": "v", "c": "v"}),
        ([], {"a": None, "b": None, "c": None}),
    ]
    failures = []

    for args, expected in cases:
        values, _ = invoke(cli, args)

        if values != expected:
            failures.append(f"{args}: got {values!r}, want {expected!r}")

    assert not failures, failures


def test_r7_referenced_callback_runs_first():
    calls = []

    def record(ctx, param, value):
        calls.append(param.name)
        return value

    cli = make_cli(
        click.Option(["--dest"], callback=record, is_eager=True, default_from="src"),
        click.Option(["--src"], callback=record),
    )
    values, _ = invoke(cli, ["--src", "x"])
    assert values["dest"] == "x"
    assert calls == ["src", "dest"]


def test_r7_order_kept_when_dependent_on_command_line():
    calls = []
    cli = make_cli(
        click.Option(["--src"], callback=recorder(calls)),
        click.Option(["--dest"], callback=recorder(calls), default_from="src"),
    )
    values, _ = invoke(cli, ["--dest", "y", "--src", "x"])
    assert values["dest"] == "y"
    assert calls == ["src", "dest"]


def test_r7_waits_for_every_parameter_with_the_name():
    cli = make_cli(
        click.Option(["--dest"], default_from="mode"),
        click.Option(["--upper", "mode"], flag_value="upper", default=True),
        click.Option(["--lower", "mode"], flag_value="lower"),
    )
    failures = []

    for args, expected in [([], "upper"), (["--lower"], "lower")]:
        values, _ = invoke(cli, args)

        if values != {"dest": expected, "mode": expected}:
            failures.append(f"{args}: got {values!r}, want {expected!r}")

    assert not failures, failures


def test_r7_waits_for_group_default_on_later_member():
    cli = make_cli(
        click.Option(["--dest"], default_from="mode"),
        click.Option(["--lower", "mode"], flag_value="lower"),
        click.Option(["--upper", "mode"], flag_value="upper", default=True),
    )
    values, _ = invoke(cli, [])
    assert values == {"dest": "upper", "mode": "upper"}


# R8


def test_r8_rejects_invalid_default_from():
    message = "'default_from' must be a non-empty string or None."
    failures = []

    for bad in (1, 0, False, b"src", b"", ["src"], [], (), ""):
        for label, make in (
            ("option", lambda: click.Option(["--dest"], default_from=bad)),
            (
                "argument",
                lambda: click.Argument(["dest"], required=False, default_from=bad),
            ),
        ):
            got = outcome(make)

            if got != ("TypeError", message):
                failures.append(f"{label} {bad!r}: {got!r}")

    assert not failures, failures


def test_r8_accepts_blank_and_str_subclass():
    failures = []

    for good in ("   ", Name("src")):
        for label, make in (
            ("option", lambda: click.Option(["--dest"], default_from=good)),
            (
                "argument",
                lambda: click.Argument(["dest"], required=False, default_from=good),
            ),
        ):
            got = outcome(make)

            if got != (None, None):
                failures.append(f"{label} {good!r}: {got!r}")

    assert not failures, failures


# R9


def test_r9_rejects_self_reference():
    cases = [
        (lambda: click.Option(["--dest"], default_from="dest"), "dest"),
        (
            lambda: click.Option(["-o", "--out-file"], default_from="out_file"),
            "out_file",
        ),
        (lambda: click.Argument(["src"], required=False, default_from="src"), "src"),
    ]
    failures = []

    for make, name in cases:
        expected = (
            "ValueError",
            f"Parameter '{name}' cannot take its default from itself.",
        )
        got = outcome(make)

        if got != expected:
            failures.append(f"{name}: got {got!r}, want {expected!r}")

    assert not failures, failures


def test_r9_message_uses_parameter_name():
    got = outcome(lambda: click.Option(["--dest"], default_from=Ref.DEST))
    assert got == ("ValueError", "Parameter 'dest' cannot take its default from itself.")


def test_r9_self_reference_is_exact():
    assert click.Option(["--dest"], default_from="DEST").default_from == "DEST"


def test_r9_option_strings_are_not_self():
    failures = []

    for ref in ("out-file", "--out-file", "-o"):
        built = outcome(lambda ref=ref: click.Option(["-o", "--out-file"], default_from=ref))

        if built != (None, None):
            failures.append(f"{ref}: construction gave {built!r}")
            continue

        cli = make_cli(click.Option(["-o", "--out-file"], default_from=ref))
        expected = (
            "ValueError",
            f"Parameter 'out_file' takes its default from '{ref}', but the"
            f" command has no parameter named '{ref}'.",
        )
        got = outcome(lambda cli=cli: cli.make_context("cli", []))

        if got != expected:
            failures.append(f"{ref}: got {got!r}, want {expected!r}")

    assert not failures, failures


# R10


def test_r10_unknown_reference():
    failures = []

    for target in ("nope", "--src", "SRC", " src"):
        cli = make_cli(
            click.Argument(["src"], required=False),
            click.Option(["--dest"], default_from=target),
        )
        expected = (
            "ValueError",
            f"Parameter 'dest' takes its default from '{target}', but the"
            f" command has no parameter named '{target}'.",
        )
        got = outcome(lambda cli=cli: cli.make_context("cli", ["x"]))

        if got != expected:
            failures.append(f"{target}: got {got!r}, want {expected!r}")

    assert not failures, failures


def test_r10_option_spelling_does_not_match():
    cli = make_cli(
        click.Option(["--out-file"]), click.Option(["--dest"], default_from="out-file")
    )
    got = outcome(lambda: cli.make_context("cli", ["--out-file", "x"]))
    assert got == (
        "ValueError",
        "Parameter 'dest' takes its default from 'out-file', but the command has no"
        " parameter named 'out-file'.",
    )


def test_r10_unexposed_parameter_is_known():
    cli = make_cli(
        click.Option(["--x"], expose_value=False),
        click.Option(["--dest"], default_from="x"),
    )
    assert outcome(lambda: cli.make_context("cli", [])) == (None, None)


def test_r10_unknown_reference_when_dependent_has_own_value():
    message = (
        "Parameter 'dest' takes its default from 'nope', but the command has no"
        " parameter named 'nope'."
    )
    cases = [
        ("command line", ["--dest", "y"], {}, {}),
        ("envvar", [], {"DEST_VAR": "e"}, {}),
        ("default_map", [], {}, {"default_map": {"dest": "m"}}),
    ]
    failures = []

    for label, args, env, settings in cases:
        cli = make_cli(
            click.Option(["--dest"], envvar="DEST_VAR", default_from="nope"),
            **settings,
        )
        result = CliRunner().invoke(cli, args, env=env)

        if not isinstance(result.exception, ValueError) or (
            str(result.exception) != message
        ):
            failures.append(f"{label}: {result.exception!r}")

    assert not failures, failures


def test_r10_unknown_reference_with_help():
    cli = make_cli(click.Option(["--dest"], default_from="nope"))
    result = CliRunner().invoke(cli, ["--help"])
    assert isinstance(result.exception, ValueError), result.output
    assert str(result.exception) == (
        "Parameter 'dest' takes its default from 'nope', but the command has no"
        " parameter named 'nope'."
    )


def test_r10_unknown_reference_on_argument():
    cli = make_cli(
        click.Option(["--src"]),
        click.Argument(["dest"], required=False, default_from="nope"),
    )
    got = outcome(lambda: cli.make_context("cli", ["y"]))
    assert got == (
        "ValueError",
        "Parameter 'dest' takes its default from 'nope', but the command has no"
        " parameter named 'nope'.",
    )


def test_r10_unknown_reference_with_resilient_parsing():
    cli = make_cli(click.Option(["--src"]), click.Option(["--dest"], default_from="nope"))
    got = outcome(lambda: cli.make_context("cli", [], resilient_parsing=True))
    assert got == (
        "ValueError",
        "Parameter 'dest' takes its default from 'nope', but the command has no"
        " parameter named 'nope'.",
    )


# R11


def test_r11_two_parameter_cycle():
    a = click.Option(["--a"], default_from="b")
    b = click.Option(["--b"], default_from="a")
    failures = []

    for params, args, name in [
        ([a, b], [], "a"),
        ([b, a], [], "b"),
        ([a, b], ["--a", "1", "--b", "2"], "a"),
    ]:
        cli = make_cli(*params)
        expected = (
            "ValueError",
            f"Circular 'default_from' reference involving parameter '{name}'.",
        )
        got = outcome(lambda cli=cli, args=args: cli.make_context("cli", args))

        if got != expected:
            failures.append(f"{[p.name for p in params]} {args}: got {got!r}")

    assert not failures, failures


def test_r11_cycle_names_first_member_in_declaration_order():
    cases = [
        # c is not on the cycle a <-> b, so b, declared next, is named.
        (
            [
                click.Option(["--c"], default_from="a"),
                click.Option(["--b"], default_from="a"),
                click.Option(["--a"], default_from="b"),
            ],
            "b",
        ),
        (
            [
                click.Option(["--y"], default_from="z"),
                click.Option(["--z"], default_from="x"),
                click.Option(["--x"], default_from="y"),
            ],
            "y",
        ),
    ]
    failures = []

    for params, name in cases:
        cli = make_cli(*params)
        expected = (
            "ValueError",
            f"Circular 'default_from' reference involving parameter '{name}'.",
        )
        got = outcome(lambda cli=cli: cli.make_context("cli", []))

        if got != expected:
            failures.append(f"{[p.name for p in params]}: got {got!r}")

    assert not failures, failures


def test_r11_cycle_through_shared_name():
    # a -> mode, and the first of the two "mode" options points back to a.
    cli = make_cli(
        click.Option(["--a"], default_from="mode"),
        click.Option(["--x", "mode"], default_from="a"),
        click.Option(["--y", "mode"]),
    )
    got = outcome(lambda: cli.make_context("cli", []))
    assert got == (
        "ValueError",
        "Circular 'default_from' reference involving parameter 'a'.",
    )


def test_r11_cycle_name_ignores_processing_order():
    failures = []

    for params, args in [
        (
            [
                click.Option(["--a"], default_from="b"),
                click.Option(["--b"], default_from="a"),
            ],
            ["--b", "2", "--a", "1"],
        ),
        (
            [
                click.Option(["--a"], default_from="b"),
                click.Option(["--b"], is_eager=True, default_from="a"),
            ],
            [],
        ),
    ]:
        cli = make_cli(*params)
        got = outcome(lambda cli=cli, args=args: cli.make_context("cli", list(args)))

        if got != (
            "ValueError",
            "Circular 'default_from' reference involving parameter 'a'.",
        ):
            failures.append(f"{args}: got {got!r}")

    assert not failures, failures


def test_r11_long_cycle():
    cli = make_cli(
        click.Option(["--a"], default_from="b"),
        click.Option(["--b"], default_from="c"),
        click.Option(["--c"], default_from="d"),
        click.Option(["--d"], default_from="e"),
        click.Option(["--e"], default_from="a"),
    )
    got = outcome(lambda: cli.make_context("cli", []))
    assert got == (
        "ValueError",
        "Circular 'default_from' reference involving parameter 'a'.",
    )


# R12


def test_r12_prompt_offers_derived_default():
    cli = make_cli(
        click.Option(["--src"]),
        click.Option(["--dest"], prompt=True, default="own", default_from="src"),
    )
    runner = CliRunner()
    failures = []

    for args, text, expected_prompt, expected in [
        (["--src", "x"], "\n", "Dest [x]:", "x"),
        (["--src", "x"], "typed\n", "Dest [x]:", "typed"),
        ([], "\n", "Dest [own]:", "own"),
    ]:
        result = runner.invoke(cli, args, input=text, standalone_mode=False)

        if result.exception is not None:
            failures.append(f"{args}: raised {result.exception!r}")
            continue

        if expected_prompt not in result.output:
            failures.append(f"{args}: prompt {result.output!r}")

        if result.return_value[0]["dest"] != expected:
            failures.append(f"{args}: got {result.return_value[0]['dest']!r}")

    assert not failures, failures


def test_r12_flag_confirm_offers_derived_default():
    cli = make_cli(
        click.Option(["--debug"], is_flag=True),
        click.Option(
            ["--trace/--no-trace"], prompt=True, default=True, default_from="debug"
        ),
    )
    runner = CliRunner()
    failures = []

    for args, expected_prompt, expected in [
        (["--debug"], "Trace [Y/n]:", True),
        ([], "Trace [y/N]:", False),
    ]:
        result = runner.invoke(cli, args, input="\n", standalone_mode=False)

        if result.exception is not None:
            failures.append(f"{args}: raised {result.exception!r}")
            continue

        if expected_prompt not in result.output:
            failures.append(f"{args}: prompt {result.output!r}")

        if result.return_value[0]["trace"] is not expected:
            failures.append(f"{args}: got {result.return_value[0]['trace']!r}")

    assert not failures, failures


def test_r12_flag_confirm_own_default_when_reference_is_none():
    runner = CliRunner()
    failures = []

    for default, expected_prompt in [(True, "Trace [Y/n]:"), (False, "Trace [y/N]:")]:
        cli = make_cli(
            click.Option(["--debug"], type=bool),
            click.Option(
                ["--trace/--no-trace"],
                prompt=True,
                default=default,
                default_from="debug",
            ),
        )
        result = runner.invoke(cli, [], input="\n", standalone_mode=False)

        if result.exception is not None:
            failures.append(f"{default}: raised {result.exception!r}")
            continue

        if expected_prompt not in result.output:
            failures.append(f"{default}: prompt {result.output!r}")

        if result.return_value[0]["trace"] is not default:
            failures.append(f"{default}: got {result.return_value[0]['trace']!r}")

    assert not failures, failures
