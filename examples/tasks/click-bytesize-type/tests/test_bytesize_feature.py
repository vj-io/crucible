"""Hidden feature tests for ``click.ByteSize``.

One test per requirement facet in instruction.md (R1..R10), named
``test_r<N>_...``. The reward is the share of these tests that pass, so it
reads as "share of the specified behaviour that works", and a failing test
points at one sentence of the spec.

Each test checks only its own requirement where it can: only the R6 test
checks the exact error wording, for example, so an implementation with the
right behaviour and the wrong message loses R6 and nothing else.
"""

import pytest

import click
from click.testing import CliRunner


def _convert(value, **kwargs):
    return click.ByteSize(**kwargs).convert(value, None, None)


def _outcome(value, **kwargs):
    """The converted value, or the exception class name if it was rejected."""
    try:
        return _convert(value, **kwargs)
    except click.BadParameter:
        return "BadParameter"


def _assert_converts(cases, **kwargs):
    wrong = {
        value: got
        for value, expected in cases.items()
        if (got := _outcome(value, **kwargs)) != expected or type(got) is not int
    }
    assert not wrong, f"wrong results (value -> got): {wrong}"


def _assert_rejects(values, **kwargs):
    accepted = {
        repr(value): got
        for value in values
        if (got := _outcome(value, **kwargs)) != "BadParameter"
    }
    assert not accepted, f"invalid values were accepted (value -> got): {accepted}"


# R1 -------------------------------------------------------------------


def test_r1_public_api():
    assert issubclass(click.ByteSize, click.ParamType)
    assert click.ByteSize.name == "bytesize"
    assert click.ByteSize().name == "bytesize"
    assert isinstance(click.ByteSize(min=None, max=None), click.ParamType)


# R2 -------------------------------------------------------------------


def test_r2_plain_byte_counts():
    _assert_converts({"0": 0, "1": 1, "1024": 1024, "7B": 7, "7b": 7, "12 B": 12})


# R3 -------------------------------------------------------------------


def test_r3_decimal_units():
    _assert_converts(
        {
            "1KB": 1000,
            "3MB": 3 * 1000**2,
            "2GB": 2 * 1000**3,
            "4TB": 4 * 1000**4,
            "250KB": 250_000,
        }
    )


def test_r3_decimal_short_forms():
    _assert_converts(
        {"1K": 1000, "3M": 3 * 1000**2, "2G": 2 * 1000**3, "4T": 4 * 1000**4}
    )


def test_r3_binary_units():
    _assert_converts(
        {
            "1KiB": 1024,
            "3MiB": 3 * 1024**2,
            "2GiB": 2 * 1024**3,
            "4TiB": 4 * 1024**4,
        }
    )


def test_r3_no_other_units():
    _assert_rejects(
        ["10Ki", "10Mi", "10Gi", "10Ti", "10XB", "10KBs", "10PB", "10bytes"]
    )


# R4 -------------------------------------------------------------------


def test_r4_units_ignore_case():
    _assert_converts(
        {
            "5kb": 5000,
            "5Kb": 5000,
            "5kB": 5000,
            "5k": 5000,
            "5kib": 5120,
            "5KIB": 5120,
            "5mIb": 5 * 1024**2,
            "5gb": 5 * 1000**3,
        }
    )


def test_r4_whitespace_allowed():
    _assert_converts(
        {
            "5 MB": 5_000_000,
            "  5MB": 5_000_000,
            "5MB  ": 5_000_000,
            "  5 MB  ": 5_000_000,
            "5\tGiB": 5 * 1024**3,
            " 42 ": 42,
        }
    )


def test_r4_whitespace_not_allowed_elsewhere():
    _assert_rejects(["10 K B", "1 0KB", "1. 5KB", "1 .5KB", "10 Ki B"])


# R5 -------------------------------------------------------------------


def test_r5_number_grammar():
    _assert_rejects(
        [
            "-1",
            "-1KB",
            "+1KB",
            "1e3",
            "1E3KB",
            ".5KB",
            "5.KB",
            "1,5KB",
            "1_000",
            "0x10",
            "1.2.3KB",
            "٣KB",
        ]
    )


def test_r5_exact_arithmetic():
    _assert_converts(
        {
            "1.5KB": 1500,
            "0.5KiB": 512,
            "2.50MB": 2_500_000,
            "1.001KB": 1001,
            "0.1GB": 100_000_000,
            "1.1TB": 1_100_000_000_000,
            "4.35MB": 4_350_000,
            "8.0": 8,
            "9007199254740993": 9007199254740993,
            "1.000000000001TB": 1_000_000_000_001,
        }
    )


def test_r5_fractional_bytes_rejected():
    _assert_rejects(
        ["1.5", "1.5B", "0.0001KB", "1.0001KB", "0.3KiB", "0.0000000000001TB"]
    )


# R6 -------------------------------------------------------------------


def test_r6_invalid_values_and_message():
    for value in ["", "   ", "KB", "ten", "10XB", "1.5B"]:
        with pytest.raises(click.BadParameter) as exc_info:
            _convert(value)

        assert exc_info.value.message == f"{value!r} is not a valid byte size."


# R7 -------------------------------------------------------------------


def test_r7_int_passthrough():
    _assert_converts({0: 0, 2048: 2048, 10**15: 10**15})


def test_r7_bool_and_negative_int_rejected():
    _assert_rejects([True, False, -1, -1024])


def test_r7_other_types_rejected():
    _assert_rejects([1.5, 2.0, 1024.0, None, b"1KB", b"12", ["1KB"], ("1", "KB")])


# R8 -------------------------------------------------------------------


def test_r8_bounds_are_inclusive():
    _assert_converts({"1KB": 1000}, min=1000, max=1000)
    _assert_converts({"1KiB": 1024, "1KB": 1000}, min="1KB", max="1 KiB")
    _assert_converts({"0": 0, "1MB": 1_000_000}, max="1MB")
    _assert_rejects(["999", "1025"], min="1KB", max="1KiB")
    _assert_rejects([999, 1025], min=1000, max=1024)


def test_r8_bound_messages():
    with pytest.raises(click.BadParameter) as exc_info:
        _convert("999", min="1KB")

    assert exc_info.value.message == "'999' is smaller than the minimum of 1000 bytes."

    with pytest.raises(click.BadParameter) as exc_info:
        _convert("1.5MiB", max="1MiB")

    assert (
        exc_info.value.message
        == "'1.5MiB' is larger than the maximum of 1048576 bytes."
    )


def test_r8_bounds_stored_as_int_bytes():
    size = click.ByteSize(min="1KiB", max="2 GB")
    assert (size.min, size.max) == (1024, 2_000_000_000)
    assert type(size.min) is int and type(size.max) is int
    assert (click.ByteSize().min, click.ByteSize().max) == (None, None)
    equal = click.ByteSize(min="1KiB", max=1024)
    assert (equal.min, equal.max) == (1024, 1024)


def test_r8_invalid_bounds_raise_value_error():
    for kwargs in [
        {"min": "nope"},
        {"max": "1.5B"},
        {"min": -1},
        {"min": True},
        {"max": 1.5},
        {"min": "2KB", "max": "1KB"},
        {"min": 10, "max": 9},
    ]:
        with pytest.raises(ValueError):
            click.ByteSize(**kwargs)


# R9 -------------------------------------------------------------------


def test_r9_info_dict():
    assert click.ByteSize(min="1KB").to_info_dict() == {
        "param_type": "ByteSize",
        "name": "bytesize",
        "min": 1000,
        "max": None,
    }


def test_r9_repr():
    assert repr(click.ByteSize()) == "ByteSize(min=None, max=None)"
    assert repr(click.ByteSize(min="1K", max=2048)) == "ByteSize(min=1000, max=2048)"


# R10 ------------------------------------------------------------------


def _cli(**type_kwargs):
    @click.command()
    @click.option("--limit", type=click.ByteSize(**type_kwargs), default="64MiB")
    @click.argument("size", type=click.ByteSize(), required=False)
    def cli(limit, size):
        click.echo(f"{type(limit).__name__}:{limit}:{size}")

    return cli


def test_r10_option_argument_and_default():
    runner = CliRunner()
    assert runner.invoke(_cli(max="1GiB"), []).output == f"int:{64 * 1024**2}:None\n"
    result = runner.invoke(_cli(max="1GiB"), ["--limit", "1.5 MB", "2KiB"])
    assert result.output == "int:1500000:2048\n"
    assert result.exit_code == 0


def test_r10_usage_error():
    runner = CliRunner()
    result = runner.invoke(_cli(max="100MiB"), ["--limit", "1GiB"])
    assert result.exit_code == 2
    assert "Invalid value for '--limit': " in result.output
    assert "1GiB" in result.output
    result = runner.invoke(_cli(), ["--limit", "big"])
    assert result.exit_code == 2
    assert "Invalid value for '--limit': " in result.output


def test_r10_help_metavar():
    assert "--limit BYTESIZE" in CliRunner().invoke(_cli(), ["--help"]).output
