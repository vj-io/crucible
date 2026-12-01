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
    for code in (1, 2, 7, 255, -1):
        result = run("--code", str(code))
        try:
            if result.check_exit(code) is not result:
                problems.append((code, "did not return the result"))
        except AssertionError as e:
            problems.append((code, str(e)))
    assert not problems, problems


def test_r3_other_int_fails():
    result = run("--code", "2")
    problems = []
    for code in (0, 1, 3, -2, 20):
        try:
            result.check_exit(code)
        except AssertionError:
            continue
        problems.append(code)
    assert not problems, f"exit code 2 passed check_exit({problems})"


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


def test_r6_headline_for_collection():
    result = run("--code", "5")
    cases = [
        ([0], "Expected exit code 0, got 5."),
        (frozenset({7}), "Expected exit code 7, got 5."),
        ((2, 0), "Expected exit code 0 or 2, got 5."),
        ([3, 1, 2, 1], "Expected exit code 1, 2 or 3, got 5."),
        (range(0, 3), "Expected exit code 0, 1 or 2, got 5."),
        ({4, -1}, "Expected exit code -1 or 4, got 5."),
        ([10, 2, 2, 10], "Expected exit code 2 or 10, got 5."),
        ((6, 9, 0, 1), "Expected exit code 0, 1, 6 or 9, got 5."),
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


def test_r9_no_exception_line_for_system_exit():
    result = run("--say", "x\n", "--code", "3")
    lines = message(result).split("\n")
    assert not [line for line in lines if line.startswith("Exception:")], lines


def test_r10_cause_is_unhandled_exception():
    result = run("--crash")
    error = failure(result, 1)
    assert error.__cause__ is result.exception
    assert isinstance(error.__cause__, ValueError)


def test_r10_no_cause_without_unhandled_exception():
    problems = []
    for result in (run("--code", "3"), run()):
        error = failure(result, 9)
        if error.__cause__ is not None:
            problems.append(repr(error.__cause__))
    assert not problems, problems


def test_r11_rejects_wrong_types():
    ok = run()
    failed = run("--code", "3")
    cases = [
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


def test_r12_rejects_empty_collection():
    problems = []
    for result in (run(), run("--code", "3")):
        for value in ([], (), set(), frozenset(), range(0), range(5, 5)):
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
