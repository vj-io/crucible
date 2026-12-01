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


def test_r2_requires_multiple():
    message = "'unique' is only valid with 'multiple'."
    failures = []

    constructions = {
        "no multiple": lambda: click.Option(["--tag"], unique=True),
        "multiple=False": lambda: click.Option(
            ["--tag"], multiple=False, unique=True
        ),
        "nargs=2": lambda: click.Option(["--tag"], nargs=2, unique=True),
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

    assert not failures, "\n".join(failures)


def test_r4_compares_converted_choice_values():
    cli = make_cli(
        "--color", type=click.Choice(["red", "blue"], case_sensitive=False), unique=True
    )
    args = ["--color", "RED", "--color", "blue", "--color", "red"]
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 2, result.output
    assert error_line("'red'", hint="'--color'") in result.output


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
    result = CliRunner().invoke(cli, ["--item", "x", "1", "--item", "x", "01"])
    assert result.exit_code == 2, result.output
    assert error_line("('x', 1)", hint="'--item'") in result.output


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
