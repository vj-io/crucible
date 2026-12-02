import collections
import enum
import numbers
import sys

import pytest

import click
from click.testing import CliRunner
from click.testing import Result


@click.command()
@click.option("--code", type=int, default=0)
@click.option("--crash", is_flag=True)
@click.option("--say", multiple=True)
@click.option("--err", multiple=True)
def cli(code, crash, say, err):
    for line in say:
        click.echo(line, nl=False)
    for line in err:
        click.echo(line, nl=False, err=True)
    if crash:
        raise ValueError("boom")
    if code:
        sys.exit(code)


def run(*args):
    return CliRunner().invoke(cli, list(args))


def failure(result, *args, **kwargs):
    with pytest.raises(AssertionError) as excinfo:
        result.check_exit(*args, **kwargs)
    return excinfo.value


def message(result, *args, **kwargs):
    return str(failure(result, *args, **kwargs))


def test_r1_returns_same_result_on_success():
    result = run()
    assert result.check_exit() is result
    other = run("--code", "3")
    assert other.check_exit(3) is other
    assert other.check_exit(code=3) is other


def test_r1_chains_after_invoke():
    out = CliRunner().invoke(cli, ["--say", "hi\n"]).check_exit().output
    assert out == "hi\n"


def test_r2_default_passes_on_zero():
    result = run("--say", "ok\n")
    assert result.exit_code == 0
    assert result.check_exit() is result


def test_r2_default_fails_on_nonzero():
    problems = []
    for code in (1, 2, 3, 127, 255, -1):
        result = run("--code", str(code))
        try:
            result.check_exit()
        except AssertionError:
            continue
        problems.append(code)
    assert not problems, f"check_exit() did not fail for exit codes {problems}"


def test_r3_matching_int_passes():
    problems = []
    for code in (1, 2, 7, 255, -1, 256, 300, 1000):
        result = run("--code", str(code))
        assert result.exit_code == code
        try:
            if result.check_exit(code) is not result:
                problems.append((code, "did not return the result"))
        except Exception as e:
            problems.append((code, repr(e)))
    assert not problems, problems


def test_r3_other_int_fails():
    result = run("--code", "2")
    problems = []
    for code in (0, 1, 3, -2, 20, 258, -254, 514):
        try:
            result.check_exit(code)
        except AssertionError:
            continue
        problems.append(code)
    assert not problems, f"exit code 2 passed check_exit({problems})"


def test_r3_other_int_fails_for_exit_code_zero():
    result = run()
    assert result.exit_code == 0
    problems = []
    for code in (1, 3, -1, 256, -256):
        try:
            result.check_exit(code)
        except AssertionError:
            continue
        problems.append(code)
    assert not problems, f"exit code 0 passed check_exit({problems})"


def test_r3_ints_beyond_32_bits():
    ok = run()
    for code in (2**31, -(2**31) - 1, 2**64):
        result = run("--code", str(code))
        assert result.exit_code == code
        assert result.check_exit(code) is result
        assert result.check_exit([0, code]) is result
        assert message(ok, code).split("\n")[0] == (
            f"Expected exit code {code}, got 0."
        )


def test_r4_collection_member_passes():
    result = run("--code", "2")
    problems = []
    for codes in ((0, 2), [2], {1, 2}, frozenset({2, 5}), range(0, 3), range(2, 3)):
        try:
            if result.check_exit(codes) is not result:
                problems.append((codes, "did not return the result"))
        except Exception as e:
            problems.append((codes, repr(e)))
    assert not problems, problems


def test_r4_collection_non_member_fails():
    result = run("--code", "2")
    problems = []
    for codes in (
        (0, 1),
        [0, 3],
        {1},
        frozenset({0, 4}),
        range(0, 2),
        range(3, 10),
        range(0, 10, 3),
    ):
        try:
            result.check_exit(codes)
        except AssertionError:
            continue
        except Exception as e:
            problems.append((codes, repr(e)))
            continue
        problems.append((codes, "passed"))
    assert not problems, problems


def test_r4_collection_subclasses():
    class Codes(list):
        pass

    class CodeSet(frozenset):
        pass

    class CodeBag(set):
        pass

    Pair = collections.namedtuple("Pair", "a b")
    result = run("--code", "2")
    problems = []
    for codes in (Codes([2]), Pair(0, 2), CodeSet({2, 5}), CodeBag({2, 7})):
        try:
            if result.check_exit(codes) is not result:
                problems.append((codes, "did not return the result"))
        except Exception as e:
            problems.append((codes, repr(e)))
    for codes in (Codes([0, 3]), Pair(0, 1), CodeSet({4}), CodeBag({0})):
        try:
            result.check_exit(codes)
        except AssertionError:
            continue
        except Exception as e:
            problems.append((codes, repr(e)))
            continue
        problems.append((codes, "passed"))
    assert not problems, problems


def test_r5_raises_assertion_error():
    error = failure(run("--code", "2"))
    assert isinstance(error, AssertionError)


def test_r5_headline_for_int():
    cases = [
        (run("--code", "2"), (), "Expected exit code 0, got 2."),
        (run("--code", "3"), (-1,), "Expected exit code -1, got 3."),
        (run(), (4,), "Expected exit code 4, got 0."),
        (run("--code", "-1"), (1,), "Expected exit code 1, got -1."),
    ]
    problems = []
    for result, args, expected in cases:
        first = message(result, *args).split("\n")[0]
        if first != expected:
            problems.append((args, first, expected))
    assert not problems, problems


def test_r5_headline_is_decimal_for_int_subclass():
    class Code(int):
        __str__ = int.__repr__

        def __repr__(self):
            return f"<Code {int(self)}>"

    result = run("--code", "2")
    assert message(result, Code(3)).split("\n")[0] == "Expected exit code 3, got 2."
    assert message(result, [Code(3), Code(0)]).split("\n")[0] == (
        "Expected exit code 0 or 3, got 2."
    )


def test_r5_actual_is_decimal_for_int_subclass():
    class Status(enum.IntEnum):
        OK = 0
        FAIL = 3

    class Code(int):
        __str__ = int.__repr__

        def __repr__(self):
            return f"<Code {int(self)}>"

    @click.command()
    def fails():
        sys.exit(Status.FAIL)

    invoked = CliRunner().invoke(fails)
    assert invoked.exit_code == 3
    assert message(invoked).split("\n")[0] == "Expected exit code 0, got 3."
    constructed = Result(CliRunner(), b"", b"", b"", None, Code(4), None)
    assert message(constructed).split("\n")[0] == "Expected exit code 0, got 4."


def test_r6_headline_for_collection():
    result = run("--code", "5")
    cases = [
        ([0], "Expected exit code 0, got 5."),
        (frozenset({7}), "Expected exit code 7, got 5."),
        ((2, 0), "Expected exit code 0 or 2, got 5."),
        ([3, 1, 2, 1], "Expected exit code 1, 2 or 3, got 5."),
        (range(0, 3), "Expected exit code 0, 1 or 2, got 5."),
        ({4, -1}, "Expected exit code -1 or 4, got 5."),
        ({-3, 1}, "Expected exit code -3 or 1, got 5."),
        ((-2, 2, -5), "Expected exit code -5, -2 or 2, got 5."),
        ([10, 2, 2, 10], "Expected exit code 2 or 10, got 5."),
        ((6, 9, 0, 1), "Expected exit code 0, 1, 6 or 9, got 5."),
        (range(3, 0, -1), "Expected exit code 1, 2 or 3, got 5."),
        (range(9, -1, -3), "Expected exit code 0, 3, 6 or 9, got 5."),
        ([3, 3], "Expected exit code 3, got 5."),
        ((7, 7, 7), "Expected exit code 7, got 5."),
        (range(6, 13), "Expected exit code 6, 7, 8, 9, 10, 11 or 12, got 5."),
        (
            [8, 0, 1, 2, 3, 4, 6, 7],
            "Expected exit code 0, 1, 2, 3, 4, 6, 7 or 8, got 5.",
        ),
    ]
    problems = []
    for codes, expected in cases:
        first = message(result, codes).split("\n")[0]
        if first != expected:
            problems.append((codes, first, expected))
    assert not problems, problems


def test_r7_output_section():
    result = run("--say", "line one\nline two\n", "--code", "3")
    assert message(result) == (
        "Expected exit code 0, got 3.\nOutput:\nline one\nline two"
    )


def test_r7_output_includes_stderr():
    result = run("--say", "out\n", "--err", "err\n", "--code", "3")
    assert message(result) == "Expected exit code 0, got 3.\nOutput:\nout\nerr"


def test_r7_trailing_newlines_removed_only():
    cases = [
        ("x\n\n\n", "Output:\nx"),
        ("a\n\nb\n", "Output:\na\n\nb"),
        ("  padded  ", "Output:\n  padded  "),
        ("\nlead", "Output:\n\nlead"),
        ("   ", "Output:\n   "),
        (" \t\n", "Output:\n \t"),
    ]
    problems = []
    for said, expected_tail in cases:
        msg = message(run("--say", said, "--code", "3"))
        expected = "Expected exit code 0, got 3.\n" + expected_tail
        if msg != expected:
            problems.append((said, msg, expected))
    assert not problems, problems


def test_r7_empty_output():
    problems = []
    for args in (("--code", "4"), ("--code", "4", "--say", "\n\n")):
        msg = message(run(*args))
        expected = "Expected exit code 0, got 4.\nOutput: (empty)"
        if msg != expected:
            problems.append((args, msg))
    assert not problems, problems


def test_r7_output_keeps_write_order():
    @click.command()
    def err_first():
        click.echo("first", err=True)
        click.echo("second")
        sys.exit(3)

    result = CliRunner().invoke(err_first)
    assert result.output == "first\nsecond\n"
    assert message(result) == "Expected exit code 0, got 3.\nOutput:\nfirst\nsecond"


def test_r7_output_of_constructed_result():
    result = Result(CliRunner(), b"out\n", b"err\n", b"mixed\n", None, 3, None)
    assert message(result) == "Expected exit code 0, got 3.\nOutput:\nmixed"


def test_r7_output_uses_result_output_line_endings():
    result = Result(CliRunner(), b"", b"", b"a\r\nb\r\n", None, 3, None)
    assert result.output == "a\nb\n"
    assert message(result) == "Expected exit code 0, got 3.\nOutput:\na\nb"


def test_r7_other_characters_are_kept():
    cases = [
        (b"a\rb\x0cc\x1cd\xe2\x80\xa8e\n", "a\rb\x0cc\x1cd e"),
        (b"x\r", "x\r"),
        (b"x\r\r\n", "x\r"),
        (b"x\n\r", "x\n\r"),
        (b"\r", "\r"),
    ]
    problems = []
    for raw, kept in cases:
        result = Result(CliRunner(), b"", b"", raw, None, 3, None)
        msg = message(result)
        expected = "Expected exit code 0, got 3.\nOutput:\n" + kept
        if msg != expected:
            problems.append((raw, msg, expected))
    assert not problems, problems


def test_r7_long_output_is_kept_whole():
    text = "".join(f"line {i}\n" for i in range(40))
    result = run("--say", text, "--code", "3")
    assert message(result) == "Expected exit code 0, got 3.\nOutput:\n" + text.rstrip(
        "\n"
    )


def test_r7_usage_error_output():
    result = run("--bogus")
    assert result.exit_code == 2
    expected = "Expected exit code 0, got 2.\nOutput:\n" + result.output.rstrip("\n")
    assert "No such option" in expected
    assert message(result) == expected


def test_r8_unhandled_exception_fails_when_code_matches():
    result = run("--crash")
    assert result.exit_code == 1
    problems = []
    for codes in (1, (0, 1), [1], range(0, 5)):
        try:
            result.check_exit(codes)
        except AssertionError:
            continue
        problems.append(codes)
    assert not problems, f"crashed result passed check_exit for {problems}"


def test_r8_headline_for_unhandled_exception():
    result = run("--crash")
    cases = [
        ((), "Expected exit code 0, got 1 from an unhandled exception."),
        ((1,), "Expected exit code 1, got 1 from an unhandled exception."),
        (((0, 1),), "Expected exit code 0 or 1, got 1 from an unhandled exception."),
    ]
    problems = []
    for args, expected in cases:
        first = message(result, *args).split("\n")[0]
        if first != expected:
            problems.append((args, first, expected))
    assert not problems, problems


def test_r8_system_exit_is_not_unhandled():
    result = run("--code", "3")
    assert isinstance(result.exception, SystemExit)
    assert result.check_exit(3) is result

    @click.command()
    def says_bye():
        sys.exit("bye")

    text_exit = CliRunner().invoke(says_bye)
    assert text_exit.exit_code == 1
    assert isinstance(text_exit.exception, SystemExit)
    assert text_exit.check_exit(1) is text_exit


def test_r8_system_exit_subclass_is_not_unhandled():
    class Bye(SystemExit):
        pass

    @click.command()
    def says_bye():
        raise Bye(3)

    result = CliRunner().invoke(says_bye)
    assert isinstance(result.exception, Bye)
    assert result.exit_code == 3
    assert result.check_exit(3) is result

    constructed = Result(CliRunner(), b"", b"", b"", None, 4, Bye(4))
    assert constructed.check_exit(4) is constructed


def test_r8_base_exceptions_are_unhandled():
    problems = []
    for exc in (KeyboardInterrupt(), GeneratorExit()):
        result = Result(CliRunner(), b"", b"", b"", None, 1, exc)
        expected = "Expected exit code 1, got 1 from an unhandled exception."
        try:
            result.check_exit(1)
        except AssertionError as e:
            if str(e).split("\n")[0] != expected:
                problems.append((exc, str(e)))
            continue
        problems.append((exc, "passed"))
    assert not problems, problems


def test_r8_click_exit_is_unhandled():
    exc = click.exceptions.Exit(0)
    assert not isinstance(exc, SystemExit)
    result = Result(CliRunner(), b"", b"", b"", None, 0, exc)
    assert message(result).split("\n")[0] == (
        "Expected exit code 0, got 0 from an unhandled exception."
    )


def test_r8_falsy_exception_is_unhandled():
    class Falsy(Exception):
        def __bool__(self):
            return False

    class Empty(Exception):
        def __len__(self):
            return 0

    problems = []
    for exc in (Falsy("x"), Empty("y")):
        assert not exc
        result = Result(CliRunner(), b"", b"", b"", None, 1, exc)
        expected = "Expected exit code 1, got 1 from an unhandled exception."
        try:
            result.check_exit(1)
        except AssertionError as e:
            if str(e).split("\n")[0] != expected:
                problems.append((exc, str(e)))
            continue
        problems.append((exc, "passed"))
    assert not problems, problems


def test_r9_exception_line():
    result = run("--say", "hello\n", "--crash")
    assert message(result) == (
        "Expected exit code 0, got 1 from an unhandled exception.\n"
        "Exception: ValueError('boom')\n"
        "Output:\nhello"
    )


def test_r9_exception_line_for_constructed_result():
    runner = CliRunner()
    result = Result(runner, b"", b"", b"", None, 0, KeyError("k"))
    assert message(result) == (
        "Expected exit code 0, got 0 from an unhandled exception.\n"
        "Exception: KeyError('k')\n"
        "Output: (empty)"
    )


def test_r9_exception_line_is_repr():
    class Custom(Exception):
        def __repr__(self):
            return "<custom failure>"

    cases = [
        (ValueError("a", 2), "Exception: ValueError('a', 2)"),
        (RuntimeError(), "Exception: RuntimeError()"),
        (Custom("x"), "Exception: <custom failure>"),
        (ValueError("x" * 60), "Exception: ValueError('" + "x" * 60 + "')"),
        (ValueError("café"), "Exception: ValueError('café')"),
    ]
    problems = []
    for exc, expected in cases:
        result = Result(CliRunner(), b"", b"", b"", None, 1, exc)
        try:
            second = message(result).split("\n")[1]
        except Exception as e:
            problems.append((exc, repr(e)))
            continue
        if second != expected:
            problems.append((exc, second, expected))
    assert not problems, problems


def test_r9_exception_line_for_base_exceptions():
    problems = []
    for exc, expected in (
        (KeyboardInterrupt(), "Exception: KeyboardInterrupt()"),
        (GeneratorExit(), "Exception: GeneratorExit()"),
    ):
        result = Result(CliRunner(), b"", b"", b"", None, 1, exc)
        lines = message(result, 1).split("\n")
        if lines[1:2] != [expected]:
            problems.append((exc, lines))
    assert not problems, problems


def test_r9_no_exception_line_for_system_exit():
    result = run("--say", "x\n", "--code", "3")
    lines = message(result).split("\n")
    assert not [line for line in lines if line.startswith("Exception:")], lines


def test_r10_cause_is_unhandled_exception():
    result = run("--crash")
    error = failure(result, 1)
    assert error.__cause__ is result.exception
    assert isinstance(error.__cause__, ValueError)


def test_r10_cause_when_exit_code_also_mismatches():
    result = run("--crash")
    constructed = Result(CliRunner(), b"", b"", b"", None, 7, KeyError("k"))
    problems = []
    for res, args in (
        (result, ()),
        (result, (0,)),
        (result, ([0, 2],)),
        (constructed, ()),
        (constructed, (1,)),
    ):
        error = failure(res, *args)
        if error.__cause__ is not res.exception:
            problems.append((res, args, error.__cause__))
    assert not problems, problems


def test_r10_no_cause_without_unhandled_exception():
    problems = []
    for result in (run("--code", "3"), run()):
        error = failure(result, 9)
        if error.__cause__ is not None:
            problems.append(repr(error.__cause__))
    assert not problems, problems


def test_r10_cause_for_constructed_result():
    problems = []
    for exc in (ValueError("x"), KeyboardInterrupt(), GeneratorExit()):
        result = Result(CliRunner(), b"", b"", b"", None, 1, exc)
        assert result.exc_info is None
        error = failure(result, 1)
        if error.__cause__ is not exc:
            problems.append((exc, error.__cause__))
    assert not problems, problems


def test_r11_rejects_wrong_types():
    class Index:
        def __index__(self):
            return 0

    class Integral:
        pass

    numbers.Integral.register(Integral)

    class Disguised:
        @property
        def __class__(self):
            return str

    ok = run()
    failed = run("--code", "3")
    crashed = run("--crash")
    cases = [
        (ok, Integral(), "Integral"),
        (ok, [0, Integral()], "Integral"),
        (ok, Disguised(), "Disguised"),
        (ok, [0, Disguised()], "Disguised"),
        (crashed, "1", "str"),
        (crashed, 1.0, "float"),
        (crashed, True, "bool"),
        (crashed, [1, None], "NoneType"),
        (ok, False, "bool"),
        (failed, True, "bool"),
        (ok, "0", "str"),
        (failed, "3", "str"),
        (ok, 0.0, "float"),
        (ok, None, "NoneType"),
        (ok, b"\x00", "bytes"),
        (ok, {0: "zero"}, "dict"),
        (ok, iter([0]), "list_iterator"),
        (ok, [0, "1", 2.0], "str"),
        (ok, (0, False), "bool"),
        (ok, {0.0}, "float"),
        (ok, frozenset({None}), "NoneType"),
        (ok, [[0]], "list"),
        (ok, collections.deque([0]), "deque"),
        (ok, bytearray(b"\x00"), "bytearray"),
        (ok, {0: "zero"}.keys(), "dict_keys"),
        (ok, {"zero": 0}.values(), "dict_values"),
        (ok, (c for c in (0, 2)), "generator"),
        (ok, [False, "x"], "bool"),
        (ok, ["x", False], "str"),
        (ok, "", "str"),
        (ok, b"", "bytes"),
        (ok, {}, "dict"),
        (ok, collections.deque(), "deque"),
        (ok, Index(), "Index"),
        (ok, [0, Index()], "Index"),
    ]
    problems = []
    for result, value, type_name in cases:
        expected = (
            f"code must be an int or a collection of ints, not '{type_name}'."
        )
        try:
            result.check_exit(value)
        except TypeError as e:
            if str(e) != expected:
                problems.append((value, str(e), expected))
            continue
        except Exception as e:
            problems.append((value, repr(e)))
            continue
        problems.append((value, "accepted"))
    assert not problems, problems


def test_r11_accepts_int_subclasses():
    class Code(enum.IntEnum):
        OK = 0
        FAIL = 3

    class MyInt(int):
        pass

    ok = run()
    failed = run("--code", "3")
    assert ok.check_exit(Code.OK) is ok
    assert failed.check_exit(Code.FAIL) is failed
    assert failed.check_exit([Code.OK, Code.FAIL]) is failed
    assert failed.check_exit(MyInt(3)) is failed
    assert failed.check_exit((MyInt(0), MyInt(3))) is failed
    failure(ok, Code.FAIL)
    failure(failed, [Code.OK])
    assert message(failed, MyInt(4)).split("\n")[0] == "Expected exit code 4, got 3."


def test_r12_rejects_empty_collection():
    problems = []
    for result in (run(), run("--code", "3"), run("--crash")):
        for value in (
            [],
            (),
            set(),
            frozenset(),
            range(0),
            range(5, 5),
            range(0, 5, -1),
            range(3, 3, -1),
        ):
            try:
                result.check_exit(value)
            except ValueError as e:
                if str(e) != "code must not be empty.":
                    problems.append((value, str(e)))
                continue
            except Exception as e:
                problems.append((value, repr(e)))
                continue
            problems.append((value, "accepted"))
    assert not problems, problems


def test_r12_negative_step_range_is_not_empty():
    result = run("--code", "3")
    assert result.check_exit(range(5, 0, -1)) is result
    assert result.check_exit(range(3, 2, -1)) is result
    assert message(result, range(2, 0, -1)).split("\n")[0] == (
        "Expected exit code 1 or 2, got 3."
    )
