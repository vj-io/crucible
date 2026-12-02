import datetime
import uuid

import pytest

import click
from click.testing import CliRunner


def make_cli(*decls, **kwargs):
    """A command with one repeatable option that echoes the repr of its value."""
    decls = decls or ("--tag",)

    @click.command()
    @click.option(*decls, multiple=True, **kwargs)
    def cli(**params):
        (value,) = params.values()
        click.echo(repr(value))

    return cli


def error_line(value_repr, hint="'--tag'"):
    return (
        f"Error: Invalid value for {hint}: Value {value_repr} was given more than once."
    )


def test_r1_attribute_true():
    opt = click.Option(["--tag"], multiple=True, unique=True)
    assert opt.unique is True


def test_r1_attribute_defaults_to_false():
    opt = click.Option(["--tag"], multiple=True)
    assert opt.unique is False


def test_r1_unique_false_keeps_repeats():
    cli = make_cli(unique=False)
    result = CliRunner().invoke(cli, ["--tag", "a", "--tag", "a", "--tag", "b"])
    assert result.exit_code == 0, result.output
    assert result.output == "('a', 'a', 'b')\n"


def test_r1_existing_positional_parameters_unchanged():
    # Every parameter click.Option had before, passed by position, in order.
    opt = click.Option(
        ["--tag"],  # param_decls
        "yes",  # show_default
        False,  # prompt
        False,  # confirmation_prompt
        False,  # prompt_required
        True,  # hide_input
        False,  # is_flag
        None,  # flag_value
        True,  # multiple
        False,  # count
        False,  # allow_from_autoenv
        int,  # type
        "Some help.",  # help
        True,  # hidden
        False,  # show_choices
        True,  # show_envvar
        "Use --other.",  # deprecated
    )
    assert opt.unique is False
    assert opt.deprecated == "Use --other."
    assert opt.show_default == "yes"
    assert opt.prompt is None
    assert opt.confirmation_prompt is False
    assert opt.prompt_required is False
    assert opt.hide_input is True
    assert opt.is_flag is False
    assert opt.flag_value is None
    assert opt.multiple is True
    assert opt.count is False
    assert opt.allow_from_autoenv is False
    assert isinstance(opt.type, click.types.IntParamType)
    assert opt.help.startswith("Some help.")
    assert opt.hidden is True
    assert opt.show_choices is False
    assert opt.show_envvar is True


def test_r2_requires_multiple():
    message = "'unique' is only valid with 'multiple'."
    failures = []

    constructions = {
        "no multiple": lambda: click.Option(["--tag"], unique=True),
        "multiple=False": lambda: click.Option(
            ["--tag"], multiple=False, unique=True
        ),
        "nargs=2": lambda: click.Option(["--tag"], nargs=2, unique=True),
        "is_flag": lambda: click.Option(["--v"], is_flag=True, unique=True),
        "count": lambda: click.Option(["--v"], count=True, unique=True),
        "decorator": lambda: click.option("--tag", unique=True)(lambda tag: None),
    }

    for label, build in constructions.items():
        try:
            build()
        except TypeError as e:
            if str(e) != message:
                failures.append(f"{label}: wrong message {str(e)!r}")
        except Exception as e:
            failures.append(f"{label}: raised {type(e).__name__}: {e}")
        else:
            failures.append(f"{label}: no error raised")

    assert not failures, "\n".join(failures)


def test_r2_unique_false_without_multiple_is_allowed():
    opt = click.Option(["--tag"], unique=False)
    assert opt.unique is False
    assert opt.multiple is False


def test_r2_multiple_flag_is_allowed():
    opt = click.Option(["--v"], is_flag=True, multiple=True, unique=True)
    assert opt.unique is True

    cli = make_cli("--v", is_flag=True, unique=True)
    runner = CliRunner()

    ok = runner.invoke(cli, ["--v"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "(True,)\n"

    bad = runner.invoke(cli, ["--v", "--v"])
    assert bad.exit_code == 2, bad.output
    assert error_line("True", hint="'--v'") in bad.output


def test_r2_multiple_non_bool_flag_is_allowed():
    opt = click.Option(
        ["--v"], is_flag=True, flag_value="x", multiple=True, unique=True
    )
    assert opt.unique is True

    cli = make_cli("--v", is_flag=True, flag_value="x", unique=True)
    runner = CliRunner()

    ok = runner.invoke(cli, ["--v"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "('x',)\n"

    bad = runner.invoke(cli, ["--v", "--v"])
    assert bad.exit_code == 2, bad.output
    assert error_line("'x'", hint="'--v'") in bad.output


def test_r2_multiple_prompt_option_is_allowed():
    opt = click.Option(["--tag"], multiple=True, prompt=True, unique=True)
    assert opt.unique is True

    cli = make_cli(prompt=True, unique=True)
    runner = CliRunner()

    ok = runner.invoke(cli, ["--tag", "a", "--tag", "b"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "('a', 'b')\n"

    bad = runner.invoke(cli, ["--tag", "a", "--tag", "a"])
    assert bad.exit_code == 2, bad.output
    assert error_line("'a'") in bad.output


def test_r3_rejects_repeated_value():
    cli = make_cli(unique=True)
    result = CliRunner().invoke(cli, ["--tag", "a", "--tag", "b", "--tag", "a"])
    assert result.exit_code == 2, result.output
    assert error_line("'a'") in result.output
    assert "('a'" not in result.output


def test_r3_raises_bad_parameter():
    cli = make_cli(unique=True)

    with pytest.raises(click.BadParameter) as exc_info:
        cli.main(["--tag", "x", "--tag", "x"], standalone_mode=False)

    assert exc_info.value.format_message() == (
        "Invalid value for '--tag': Value 'x' was given more than once."
    )


def test_r3_reports_first_repeat():
    cli = make_cli(unique=True)
    runner = CliRunner()
    cases = [
        (["a", "b", "c", "b", "a"], "'b'"),
        (["x", "y", "y", "x"], "'y'"),
        (["p", "q", "r", "s", "p"], "'p'"),
        (["m", "m"], "'m'"),
        (["", "z", ""], "''"),
        (["a", "b", "a", "b"], "'a'"),
        (["c", "d", "e", "d", "c", "e"], "'d'"),
        ([f"v{i}" for i in range(40)] + ["v3"], "'v3'"),
    ]
    failures = []

    for values, expected in cases:
        args = [part for v in values for part in ("--tag", v)]
        result = runner.invoke(cli, args)
        line = error_line(expected)
        if result.exit_code != 2 or line not in result.output:
            failures.append(
                f"{values}: exit {result.exit_code}, output {result.output!r},"
                f" expected {line!r}"
            )

    assert not failures, "\n".join(failures)


def test_r3_distinct_values_kept_in_order():
    cli = make_cli(unique=True)
    runner = CliRunner()
    cases = [
        ([], "()\n"),
        (["--tag", "only"], "('only',)\n"),
        (["--tag", "b", "--tag", "a", "--tag", "c"], "('b', 'a', 'c')\n"),
        (["--tag", "a", "--tag", "A"], "('a', 'A')\n"),
        (["--tag", "a", "--tag", "a "], "('a', 'a ')\n"),
    ]
    failures = []

    for args, expected in cases:
        result = runner.invoke(cli, args)
        if result.exit_code != 0 or result.output != expected:
            failures.append(
                f"{args}: exit {result.exit_code}, output {result.output!r},"
                f" expected {expected!r}"
            )

    assert not failures, "\n".join(failures)


def test_r3_hint_names_every_spelling():
    cli = make_cli("-t", "--tag", unique=True)
    result = CliRunner().invoke(cli, ["-t", "a", "--tag", "a"])
    assert result.exit_code == 2, result.output
    assert error_line("'a'", hint="'-t' / '--tag'") in result.output


def test_r3_message_uses_repr():
    cli = make_cli(unique=True)
    runner = CliRunner()
    failures = []

    for value in ("it's", "a\\b", 'say "hi"', "café", "x" * 80):
        result = runner.invoke(cli, ["--tag", value, "--tag", value])
        line = error_line(repr(value))
        if result.exit_code != 2 or line not in result.output:
            failures.append(f"{value!r}: exit {result.exit_code}, {result.output!r}")

    assert not failures, "\n".join(failures)


def test_r3_message_uses_repr_of_non_string_values():
    runner = CliRunner()
    failures = []
    u = "12345678-1234-5678-1234-567812345678"
    cases = [
        (click.DateTime(), ["2020-01-01", "2020-01-01"], datetime.datetime(2020, 1, 1)),
        (click.UUID, [u, u], uuid.UUID(u)),
    ]

    for type_, values, converted in cases:
        cli = make_cli("--x", type=type_, unique=True)
        argv = [part for v in values for part in ("--x", v)]
        result = runner.invoke(cli, argv)
        line = error_line(repr(converted), hint="'--x'")
        if result.exit_code != 2 or line not in result.output:
            failures.append(f"{values}: exit {result.exit_code}, {result.output!r}")

    assert not failures, "\n".join(failures)


def test_r3_reports_the_repeating_value():
    cli = make_cli("--x", type=float, unique=True)
    runner = CliRunner()
    failures = []

    for args, expected in ((["0", "-0"], "-0.0"), (["-0", "0"], "0.0")):
        argv = [part for v in args for part in ("--x", v)]
        result = runner.invoke(cli, argv)
        line = error_line(expected, hint="'--x'")
        if result.exit_code != 2 or line not in result.output:
            failures.append(f"{args}: exit {result.exit_code}, {result.output!r}")

    assert not failures, "\n".join(failures)


def test_r4_compares_converted_int_values():
    cli = make_cli("--n", type=int, unique=True)
    runner = CliRunner()
    failures = []

    for args in (["1", "01"], ["1", "+1"], ["7", "3", "007"]):
        argv = [part for v in args for part in ("--n", v)]
        result = runner.invoke(cli, argv)
        expected = error_line("7" if "7" in args else "1", hint="'--n'")
        if result.exit_code != 2 or expected not in result.output:
            failures.append(f"{args}: exit {result.exit_code}, {result.output!r}")

    result = runner.invoke(cli, ["--n", "1", "--n", "10", "--n", "-1"])
    if result.exit_code != 0 or result.output != "(1, 10, -1)\n":
        failures.append(f"distinct ints: exit {result.exit_code}, {result.output!r}")

    # -1 and -2 have the same hash in CPython but are not equal.
    result = runner.invoke(cli, ["--n", "-1", "--n", "-2"])
    if result.exit_code != 0 or result.output != "(-1, -2)\n":
        failures.append(f"-1 and -2: exit {result.exit_code}, {result.output!r}")

    assert not failures, "\n".join(failures)


def test_r4_values_compared_with_eq_across_types():
    class Number(click.ParamType):
        name = "number"

        def convert(self, value, param, ctx):
            return float(value) if "." in value else int(value)

    cli = make_cli("--x", type=Number(), unique=True)
    runner = CliRunner()
    failures = []

    for args, expected in ((["1", "1.0"], "1.0"), (["2.0", "3", "2"], "2")):
        argv = [part for v in args for part in ("--x", v)]
        result = runner.invoke(cli, argv)
        line = error_line(expected, hint="'--x'")
        if result.exit_code != 2 or line not in result.output:
            failures.append(f"{args}: exit {result.exit_code}, {result.output!r}")

    assert not failures, "\n".join(failures)


def test_r4_envvar_values_compared_after_conversion():
    cli = make_cli("--n", type=int, unique=True, envvar="NUMS")
    runner = CliRunner()

    bad = runner.invoke(cli, [], env={"NUMS": "1 01"})
    assert bad.exit_code == 2, bad.output
    assert error_line("1", hint="'--n'") in bad.output

    ok = runner.invoke(cli, [], env={"NUMS": "1 10"})
    assert ok.exit_code == 0, ok.output
    assert ok.output == "(1, 10)\n"


def test_r4_default_map_values_compared_after_conversion():
    cli = make_cli("--n", type=int, unique=True)
    result = CliRunner().invoke(cli, [], default_map={"n": ["7", "+7"]})
    assert result.exit_code == 2, result.output
    assert error_line("7", hint="'--n'") in result.output


def test_r4_compares_converted_choice_values():
    cli = make_cli(
        "--color", type=click.Choice(["red", "blue"], case_sensitive=False), unique=True
    )
    args = ["--color", "RED", "--color", "blue", "--color", "red"]
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 2, result.output
    assert error_line("'red'", hint="'--color'") in result.output


def test_r4_case_sensitive_choice_values_distinct():
    cli = make_cli("--color", type=click.Choice(["red", "RED"]), unique=True)
    runner = CliRunner()

    ok = runner.invoke(cli, ["--color", "red", "--color", "RED"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "('red', 'RED')\n"

    bad = runner.invoke(cli, ["--color", "RED", "--color", "red", "--color", "RED"])
    assert bad.exit_code == 2, bad.output
    assert error_line("'RED'", hint="'--color'") in bad.output


def test_r4_nargs_tuples_are_single_values():
    cli = make_cli("--pair", nargs=2, unique=True)
    runner = CliRunner()
    failures = []

    ok = runner.invoke(
        cli, ["--pair", "a", "b", "--pair", "b", "a", "--pair", "a", "c"]
    )
    if ok.exit_code != 0 or ok.output != "(('a', 'b'), ('b', 'a'), ('a', 'c'))\n":
        failures.append(f"distinct pairs: exit {ok.exit_code}, {ok.output!r}")

    bad = runner.invoke(
        cli, ["--pair", "a", "b", "--pair", "x", "y", "--pair", "a", "b"]
    )
    line = error_line("('a', 'b')", hint="'--pair'")
    if bad.exit_code != 2 or line not in bad.output:
        failures.append(f"repeated pair: exit {bad.exit_code}, {bad.output!r}")

    assert not failures, "\n".join(failures)


def test_r4_tuple_type_compared_after_conversion():
    cli = make_cli("--item", type=(str, int), unique=True)
    runner = CliRunner()

    result = runner.invoke(cli, ["--item", "x", "1", "--item", "x", "01"])
    assert result.exit_code == 2, result.output
    assert error_line("('x', 1)", hint="'--item'") in result.output

    ok = runner.invoke(cli, ["--item", "x", "1", "--item", "x", "2"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "(('x', 1), ('x', 2))\n"


def test_r4_float_values_compared_with_eq():
    cli = make_cli("--x", type=float, unique=True)
    runner = CliRunner()

    bad = runner.invoke(cli, ["--x", "0", "--x", "1", "--x", "-0"])
    assert bad.exit_code == 2, bad.output
    assert error_line("-0.0", hint="'--x'") in bad.output

    ok = runner.invoke(cli, ["--x", "0", "--x", "0.5"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "(0.0, 0.5)\n"

    close = runner.invoke(cli, ["--x", "1.0", "--x", "1.0000000001"])
    assert close.exit_code == 0, close.output
    assert close.output == "(1.0, 1.0000000001)\n"

    nan = runner.invoke(cli, ["--x", "nan", "--x", "nan"])
    assert nan.exit_code == 0, nan.output
    assert nan.output == "(nan, nan)\n"


def test_r4_strings_compared_exactly():
    cli = make_cli(unique=True)
    runner = CliRunner()
    nfc = "café"
    nfd = "café"

    result = runner.invoke(cli, ["--tag", nfc, "--tag", nfd])
    assert result.exit_code == 0, result.output
    assert result.output == f"{(nfc, nfd)!r}\n"

    result = runner.invoke(cli, ["--tag", "a", "--tag", "A", "--tag", "a "])
    assert result.exit_code == 0, result.output
    assert result.output == "('a', 'A', 'a ')\n"


def test_r4_unhashable_values_compared():
    class Split(click.ParamType):
        name = "split"

        def convert(self, value, param, ctx):
            return value.split(",")

    cli = make_cli("--x", type=Split(), unique=True)
    runner = CliRunner()

    ok = runner.invoke(cli, ["--x", "a,b", "--x", "b,a"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "(['a', 'b'], ['b', 'a'])\n"

    bad = runner.invoke(cli, ["--x", "a,b", "--x", "c", "--x", "a,b"])
    assert bad.exit_code == 2, bad.output
    assert error_line("['a', 'b']", hint="'--x'") in bad.output


def test_r4_unhashable_values_compared_with_eq():
    class Numbers(click.ParamType):
        name = "numbers"

        def convert(self, value, param, ctx):
            return [float(p) if "." in p else int(p) for p in value.split(",")]

    cli = make_cli("--x", type=Numbers(), unique=True)
    runner = CliRunner()

    bad = runner.invoke(cli, ["--x", "1", "--x", "1.0"])
    assert bad.exit_code == 2, bad.output
    assert error_line("[1.0]", hint="'--x'") in bad.output

    ok = runner.invoke(cli, ["--x", "1,2", "--x", "2,1"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "([1, 2], [2, 1])\n"


def test_r5_envvar_value_checked():
    cli = make_cli(unique=True, envvar="TAGS")
    runner = CliRunner()

    bad = runner.invoke(cli, [], env={"TAGS": "a b a"})
    assert bad.exit_code == 2, bad.output
    assert error_line("'a'") in bad.output

    ok = runner.invoke(cli, [], env={"TAGS": "a b c"})
    assert ok.exit_code == 0, ok.output
    assert ok.output == "('a', 'b', 'c')\n"


def test_r5_auto_envvar_value_checked():
    cli = make_cli(unique=True)
    result = CliRunner().invoke(
        cli, [], auto_envvar_prefix="APP", env={"APP_TAG": "x y x"}
    )
    assert result.exit_code == 2, result.output
    assert error_line("'x'") in result.output


def test_r5_command_line_replaces_envvar():
    cli = make_cli(unique=True, envvar="TAGS")
    result = CliRunner().invoke(cli, ["--tag", "a"], env={"TAGS": "a a"})
    assert result.exit_code == 0, result.output
    assert result.output == "('a',)\n"


def test_r5_default_map_value_checked():
    cli = make_cli(unique=True)
    result = CliRunner().invoke(cli, [], default_map={"tag": ["q", "r", "q"]})
    assert result.exit_code == 2, result.output
    assert error_line("'q'") in result.output


def test_r5_default_value_checked():
    cli = make_cli(unique=True, default=["d", "e", "d"])
    runner = CliRunner()

    bad = runner.invoke(cli, [])
    assert bad.exit_code == 2, bad.output
    assert error_line("'d'") in bad.output

    ok = runner.invoke(cli, ["--tag", "d", "--tag", "e"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "('d', 'e')\n"


def test_r5_tuple_default_and_default_map_checked():
    runner = CliRunner()

    cli = make_cli(unique=True, default=("d", "e", "d"))
    bad = runner.invoke(cli, [])
    assert bad.exit_code == 2, bad.output
    assert error_line("'d'") in bad.output

    cli = make_cli(unique=True)
    bad = runner.invoke(cli, [], default_map={"tag": ("q", "r", "q")})
    assert bad.exit_code == 2, bad.output
    assert error_line("'q'") in bad.output


def test_r5_ctx_invoke_default_checked():
    def make_outer(default):
        @click.command()
        @click.option("--tag", multiple=True, unique=True, default=default)
        def other(tag):
            click.echo(repr(tag))

        @click.command()
        @click.pass_context
        def outer(ctx):
            ctx.invoke(other)

        return outer

    runner = CliRunner()

    bad = runner.invoke(make_outer(["d", "e", "d"]), [])
    assert bad.exit_code == 2, bad.output
    assert error_line("'d'") in bad.output

    ok = runner.invoke(make_outer(["d", "e"]), [])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "('d', 'e')\n"


def test_r5_unused_default_not_checked():
    cli = make_cli(unique=True, envvar="TAGS", default=["d", "e", "d"])
    runner = CliRunner()

    env = runner.invoke(cli, [], env={"TAGS": "b c"})
    assert env.exit_code == 0, env.output
    assert env.output == "('b', 'c')\n"

    dmap = runner.invoke(cli, [], default_map={"tag": ["q", "r"]})
    assert dmap.exit_code == 0, dmap.output
    assert dmap.output == "('q', 'r')\n"


def test_r5_unused_default_map_not_checked():
    cli = make_cli(unique=True, envvar="TAGS")
    runner = CliRunner()
    default_map = {"tag": ["q", "q"]}

    cmdline = runner.invoke(cli, ["--tag", "a"], default_map=default_map)
    assert cmdline.exit_code == 0, cmdline.output
    assert cmdline.output == "('a',)\n"

    env = runner.invoke(cli, [], default_map=default_map, env={"TAGS": "b c"})
    assert env.exit_code == 0, env.output
    assert env.output == "('b', 'c')\n"


def test_r6_callback_not_called_on_repeat():
    calls = []

    def record(ctx, param, value):
        calls.append(value)
        return value

    cli = make_cli(unique=True, callback=record)
    result = CliRunner().invoke(cli, ["--tag", "a", "--tag", "a"])
    assert result.exit_code == 2, result.output
    assert calls == []


def test_r6_callback_receives_checked_tuple():
    calls = []

    def record(ctx, param, value):
        calls.append(value)
        return value

    cli = make_cli("--n", type=int, unique=True, callback=record)
    result = CliRunner().invoke(cli, ["--n", "3", "--n", "1"])
    assert result.exit_code == 0, result.output
    assert calls == [(3, 1)]


def test_r6_callback_result_not_checked():
    cli = make_cli(unique=True, callback=lambda ctx, param, value: value + value)
    result = CliRunner().invoke(cli, ["--tag", "a", "--tag", "b"])
    assert result.exit_code == 0, result.output
    assert result.output == "('a', 'b', 'a', 'b')\n"


def test_r6_callback_list_result_becomes_value():
    cli = make_cli(unique=True, callback=lambda ctx, param, value: [*value, *value])
    result = CliRunner().invoke(cli, ["--tag", "a", "--tag", "b"])
    assert result.exit_code == 0, result.output
    assert result.output == "['a', 'b', 'a', 'b']\n"


def test_r6_callback_none_result_becomes_value():
    cli = make_cli(unique=True, callback=lambda ctx, param, value: None)
    result = CliRunner().invoke(cli, ["--tag", "a", "--tag", "b"])
    assert result.exit_code == 0, result.output
    assert result.output == "None\n"
