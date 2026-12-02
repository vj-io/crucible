import collections
import decimal
import pathlib
import re
import uuid

import pytest

import click
from click.testing import CliRunner


def _converted(ty, cases):
    """Return a list of failure descriptions for (value, expected) cases."""
    failures = []
    for value, expected in cases:
        try:
            rv = ty.convert(value, None, None)
        except Exception as e:  # noqa: BLE001
            failures.append(f"{value!r}: raised {type(e).__name__}: {e}")
            continue
        if rv != expected or type(rv) is not tuple:
            failures.append(f"{value!r}: got {rv!r}, expected {expected!r}")
    return failures


def _messages(ty, cases):
    """Return a list of failure descriptions for (value, message) cases."""
    failures = []
    for value, expected in cases:
        try:
            rv = ty.convert(value, None, None)
        except click.BadParameter as e:
            if e.message != expected:
                failures.append(f"{value!r}: message {e.message!r}, expected {expected!r}")
        except Exception as e:  # noqa: BLE001
            failures.append(f"{value!r}: raised {type(e).__name__}: {e}")
        else:
            failures.append(f"{value!r}: returned {rv!r}, expected BadParameter")
    return failures


def _settings_cli(**option_kwargs):
    @click.command()
    @click.option("--set", "settings", **option_kwargs)
    def cli(settings):
        click.echo(repr(settings))

    return cli


def test_r1_public_paramtype_subclass():
    assert issubclass(click.KeyValue, click.ParamType)
    assert isinstance(click.KeyValue(), click.ParamType)
    assert isinstance(click.KeyValue(value_type=int, separator=":"), click.ParamType)


def test_r1_name_includes_separator():
    cases = [
        (click.KeyValue(), "key=value"),
        (click.KeyValue(separator=":"), "key:value"),
        (click.KeyValue(int, "=>"), "key=>value"),
        (click.KeyValue(separator="AS"), "keyASvalue"),
    ]
    failures = [
        f"{ty.separator!r}: name {ty.name!r}, expected {expected!r}"
        for ty, expected in cases
        if ty.name != expected
    ]
    assert not failures, failures


def test_r2_returns_key_value_tuple():
    ty = click.KeyValue()
    failures = _converted(
        ty,
        [
            ("name=alice", ("name", "alice")),
            ("a=b", ("a", "b")),
            ("Name=Alice", ("Name", "Alice")),
            ("MAX_Size=X", ("MAX_Size", "X")),
        ],
    )
    assert not failures, failures
    assert ty("name=alice") == ("name", "alice")


def test_r2_splits_at_first_separator():
    failures = _converted(
        click.KeyValue(),
        [
            ("url=http://h/?a=1&b=2", ("url", "http://h/?a=1&b=2")),
            ("a==b", ("a", "=b")),
            ("eq=1=1", ("eq", "1=1")),
        ],
    )
    assert not failures, failures


def test_r2_empty_value_allowed():
    failures = _converted(click.KeyValue(), [("key=", ("key", "")), ("k==", ("k", "="))])
    assert not failures, failures


def test_r3_key_stripped_value_kept():
    failures = _converted(
        click.KeyValue(),
        [
            (" name = alice ", ("name", " alice ")),
            ("\tkey\t=v", ("key", "v")),
            ("key=  ", ("key", "  ")),
            ("two words=x", ("two words", "x")),
            ("two  words=x", ("two  words", "x")),
            (" a \t b =x", ("a \t b", "x")),
            ("\nkey\r\n=v", ("key", "v")),
            ("\x0bk\x0c=v", ("k", "v")),
            (" k =v", ("k", "v")),
            ("\x85k\x1c=v", ("k", "v")),
            ("　k\x1f=v", ("k", "v")),
            ("k=v\n", ("k", "v\n")),
            ("k=v\r\n", ("k", "v\r\n")),
            ("﻿k=v", ("﻿k", "v")),
            ("​k​=v", ("​k​", "v")),
            ("k= v ", ("k", " v ")),
        ],
    )
    assert not failures, failures


def test_r3_pair_value_kept():
    failures = _converted(
        click.KeyValue(),
        [(("k", " v "), ("k", " v ")), (["k", "\tv\n"], ("k", "\tv\n"))],
    )
    assert not failures, failures


def test_r3_value_not_stripped_before_conversion():
    failures = _messages(
        click.KeyValue(click.Choice(["eu", "us"])),
        [
            ("region= eu", "Invalid value for key 'region': ' eu' is not one of 'eu', 'us'."),
            ("region=eu ", "Invalid value for key 'region': 'eu ' is not one of 'eu', 'us'."),
        ],
    )
    assert not failures, failures


def test_r4_missing_separator_rejected():
    failures = _messages(
        click.KeyValue(),
        [
            ("abc", "'abc' is not in KEY=VALUE format."),
            ("", "'' is not in KEY=VALUE format."),
            ("a:b", "'a:b' is not in KEY=VALUE format."),
            ("ab", "'ab' is not in KEY=VALUE format."),
            ("it's", "\"it's\" is not in KEY=VALUE format."),
            ("a\tb", "'a\\tb' is not in KEY=VALUE format."),
            ("   ", "'   ' is not in KEY=VALUE format."),
            ("\t", "'\\t' is not in KEY=VALUE format."),
        ],
    )
    assert not failures, failures


def test_r4_message_uses_separator():
    failures = _messages(
        click.KeyValue(separator=":"),
        [("a=b", "'a=b' is not in KEY:VALUE format.")],
    )
    failures += _messages(
        click.KeyValue(separator="=>"),
        [("a=b", "'a=b' is not in KEY=>VALUE format.")],
    )
    failures += _messages(
        click.KeyValue(separator="as"),
        [("a=b", "'a=b' is not in KEYASVALUE format.")],
    )
    assert not failures, failures


def test_r5_empty_key_rejected():
    failures = _messages(
        click.KeyValue(),
        [
            ("=x", "'=x' has an empty key."),
            ("=", "'=' has an empty key."),
            ("  =x", "'  =x' has an empty key."),
            ("\t= x", "'\\t= x' has an empty key."),
        ],
    )
    assert not failures, failures


def test_r6_default_value_type_is_string():
    ty = click.KeyValue()
    rv = ty.convert("n=3", None, None)
    assert rv == ("n", "3")
    assert type(rv[1]) is str
    rv = ty.convert(("a", 1), None, None)
    assert rv == ("a", "1")
    assert type(rv[1]) is str
    # click.STRING decodes bytes; builtin str() would give "b'x'".
    rv = ty.convert(("a", b"x"), None, None)
    assert rv == ("a", "x")
    assert type(rv[1]) is str


def test_r6_value_type_converts_value():
    cases = [
        (click.KeyValue(int), "n=3", ("n", 3)),
        (click.KeyValue(value_type=click.INT), "n=-7", ("n", -7)),
        (click.KeyValue(float), "x=1.5", ("x", 1.5)),
        (click.KeyValue(bool), "debug=yes", ("debug", True)),
        (click.KeyValue(click.Choice(["eu", "us"])), "region=eu", ("region", "eu")),
        (click.KeyValue(click.IntRange(0, 5)), "level=5", ("level", 5)),
        (
            click.KeyValue(uuid.UUID),
            "id=12345678-1234-5678-1234-567812345678",
            ("id", uuid.UUID("12345678-1234-5678-1234-567812345678")),
        ),
        (click.KeyValue(decimal.Decimal), "p=1.10", ("p", decimal.Decimal("1.10"))),
    ]
    failures = []
    for ty, value, expected in cases:
        try:
            rv = ty.convert(value, None, None)
        except Exception as e:  # noqa: BLE001
            failures.append(f"{value!r}: raised {type(e).__name__}: {e}")
            continue
        if rv != expected or type(rv[1]) is not type(expected[1]):
            failures.append(f"{value!r}: got {rv!r}, expected {expected!r}")
    assert not failures, failures


def test_r6_value_type_uses_context():
    @click.command(context_settings={"token_normalize_func": str.lower})
    @click.option("--set", "setting", type=click.KeyValue(click.Choice(["eu", "us"])))
    def cli(setting):
        click.echo(repr(setting))

    result = CliRunner().invoke(cli, ["--set", "region=EU"])
    assert result.exception is None, result.output
    assert result.output == "('region', 'eu')\n"


def test_r6_pair_value_uses_context():
    @click.command(context_settings={"token_normalize_func": str.lower})
    @click.option(
        "--set",
        "setting",
        type=click.KeyValue(click.Choice(["eu", "us"])),
        default=("region", "EU"),
    )
    def cli(setting):
        click.echo(repr(setting))

    result = CliRunner().invoke(cli, [])
    assert result.exception is None, result.output
    assert result.output == "('region', 'eu')\n"


def test_r7_value_error_names_key():
    failures = _messages(
        click.KeyValue(int),
        [
            ("n=x", "Invalid value for key 'n': 'x' is not a valid integer."),
            ("n=", "Invalid value for key 'n': '' is not a valid integer."),
            (" n =x", "Invalid value for key 'n': 'x' is not a valid integer."),
            (("n", "x"), "Invalid value for key 'n': 'x' is not a valid integer."),
            ("it's=x", "Invalid value for key \"it's\": 'x' is not a valid integer."),
            ("a\tb=x", "Invalid value for key 'a\\tb': 'x' is not a valid integer."),
        ],
    )
    failures += _messages(
        click.KeyValue(click.IntRange(0, 5)),
        [("level=9", "Invalid value for key 'level': 9 is not in the range 0<=x<=5.")],
    )
    assert not failures, failures


def test_r7_command_line_error_names_key():
    cli = _settings_cli(type=click.KeyValue(int), multiple=True)
    result = CliRunner().invoke(cli, ["--set", "n=x"])
    assert result.exit_code == 2
    assert (
        "Invalid value for '--set': Invalid value for key 'n': 'x' is not a valid"
        " integer." in result.output
    )


def test_r8_custom_separator():
    failures = _converted(
        click.KeyValue(separator=":"),
        [("host:example.com:8080", ("host", "example.com:8080")), ("k:", ("k", ""))],
    )
    failures += _converted(
        click.KeyValue(separator="=>"),
        [("a=>b=>c", ("a", "b=>c")), ("x=y=>z", ("x=y", "z"))],
    )
    failures += _converted(click.KeyValue(separator="."), [("a.b.c", ("a", "b.c"))])
    failures += _converted(click.KeyValue(separator="+"), [("x+y+z", ("x", "y+z"))])
    failures += _converted(
        click.KeyValue(separator=" "), [("a b c", ("a", "b c")), ("a  b", ("a", " b"))]
    )
    assert not failures, failures


def test_r8_separator_matched_exactly():
    failures = _messages(
        click.KeyValue(separator="as"),
        [("aASb", "'aASb' is not in KEYASVALUE format.")],
    )
    failures += _messages(
        click.KeyValue(separator=" "),
        [("a\tb", "'a\\tb' is not in KEY VALUE format.")],
    )
    assert not failures, failures


def test_r8_empty_separator_rejected():
    with pytest.raises(ValueError) as exc_info:
        click.KeyValue(separator="")

    assert str(exc_info.value) == "'separator' must not be empty."


def test_r9_accepts_pairs():
    failures = _converted(
        click.KeyValue(),
        [
            (("a", "1"), ("a", "1")),
            (["a", "1"], ("a", "1")),
            ((" a ", "b=c"), ("a", "b=c")),
            (("a=b", "c"), ("a=b", "c")),
            (["x=y", "=z"], ("x=y", "=z")),
        ],
    )
    failures += _converted(click.KeyValue(separator=":"), [(("h:p", "v"), ("h:p", "v"))])
    failures += _converted(
        click.KeyValue(int), [(("n", "3"), ("n", 3)), (["n", 4], ("n", 4))]
    )
    assert not failures, failures


def test_r9_accepts_tuple_and_list_subclasses():
    Pair = collections.namedtuple("Pair", "key value")

    class PairList(list):
        pass

    failures = _converted(
        click.KeyValue(),
        [(Pair("a", "1"), ("a", "1")), (PairList(["b", "2"]), ("b", "2"))],
    )
    assert not failures, failures


def test_r9_pair_with_empty_key_rejected():
    failures = _messages(
        click.KeyValue(),
        [(("", "1"), "('', '1') has an empty key."), ([" ", "1"], "[' ', '1'] has an empty key.")],
    )
    assert not failures, failures


def test_r9_rejects_other_values():
    failures = _messages(
        click.KeyValue(),
        [
            (5, "5 is not in KEY=VALUE format."),
            ((1, "x"), "(1, 'x') is not in KEY=VALUE format."),
            (("a", "b", "c"), "('a', 'b', 'c') is not in KEY=VALUE format."),
            (["a"], "['a'] is not in KEY=VALUE format."),
            ({"a": "1"}, "{'a': '1'} is not in KEY=VALUE format."),
            ({"a": 1, "b": 2}, "{'a': 1, 'b': 2} is not in KEY=VALUE format."),
            (b"a=1", "b'a=1' is not in KEY=VALUE format."),
            (None, "None is not in KEY=VALUE format."),
            (decimal.Decimal("1.5"), "Decimal('1.5') is not in KEY=VALUE format."),
            (
                pathlib.PurePosixPath("a=b"),
                "PurePosixPath('a=b') is not in KEY=VALUE format.",
            ),
            ((b"a", "1"), "(b'a', '1') is not in KEY=VALUE format."),
            (
                collections.deque(["a", "1"]),
                "deque(['a', '1']) is not in KEY=VALUE format.",
            ),
            (collections.UserList(["a", "1"]), "['a', '1'] is not in KEY=VALUE format."),
        ],
    )
    assert not failures, failures


def test_r9_non_str_pair_value_converted():
    failures = _converted(click.KeyValue(), [(("a", 1), ("a", "1"))])
    failures += _messages(
        click.KeyValue(click.IntRange(0, 5)),
        [(("l", 9), "Invalid value for key 'l': 9 is not in the range 0<=x<=5.")],
    )
    assert not failures, failures


def test_r10_multiple_collects_pairs_in_order():
    @click.command()
    @click.option("--set", "settings", type=click.KeyValue(int), multiple=True)
    def cli(settings):
        click.echo(repr(settings))
        click.echo(repr(dict(settings)))

    result = CliRunner().invoke(
        cli, ["--set", "a=1", "--set", "b=2", "--set", "a=3"]
    )
    assert result.exception is None, result.output
    assert result.output == "(('a', 1), ('b', 2), ('a', 3))\n{'a': 3, 'b': 2}\n"


def test_r10_multiple_not_given_is_empty_tuple():
    cli = _settings_cli(type=click.KeyValue(), multiple=True)
    result = CliRunner().invoke(cli, [])
    assert result.exception is None, result.output
    assert result.output == "()\n"


def test_r10_invalid_item_is_usage_error():
    cli = _settings_cli(type=click.KeyValue(), multiple=True)
    result = CliRunner().invoke(cli, ["--set", "a=1", "--set", "oops"])
    assert result.exit_code == 2
    assert "Invalid value for '--set': 'oops' is not in KEY=VALUE format." in (
        result.output
    )


def test_r11_multiple_default_strings_and_pairs():
    cli = _settings_cli(
        type=click.KeyValue(int), multiple=True, default=["a=1", ("b", "2"), ["c", 3]]
    )
    result = CliRunner().invoke(cli, [])
    assert result.exception is None, result.output
    assert result.output == "(('a', 1), ('b', 2), ('c', 3))\n"


def test_r11_command_line_replaces_default():
    cli = _settings_cli(type=click.KeyValue(int), multiple=True, default=["a=1"])
    result = CliRunner().invoke(cli, ["--set", "z=9"])
    assert result.exception is None, result.output
    assert result.output == "(('z', 9),)\n"


def test_r11_single_option_pair_default():
    cli = _settings_cli(type=click.KeyValue(int), default=("n", "5"))
    result = CliRunner().invoke(cli, [])
    assert result.exception is None, result.output
    assert result.output == "('n', 5)\n"


def test_r12_help_metavar():
    failures = []
    for ty, expected in [
        (click.KeyValue(), "KEY=VALUE"),
        (click.KeyValue(int, separator=":"), "KEY:VALUE"),
        (click.KeyValue(separator="as"), "KEYASVALUE"),
        (click.KeyValue(click.Choice(["eu", "us"])), "KEY=VALUE"),
    ]:
        for multiple in (True, False):
            cli = _settings_cli(type=ty, multiple=multiple, help="A setting.")
            result = CliRunner().invoke(cli, ["--help"])
            match = re.search(r"--set (\S+)", result.output)
            if match is None or match.group(1) != expected:
                failures.append(f"metavar {expected!r} not in help:\n{result.output}")
    assert not failures, failures
