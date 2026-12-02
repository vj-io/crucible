import sys
from io import StringIO

import pytest

import click


def render(*args, **kwargs):
    f = StringIO()
    rv = click.echo_table(*args, file=f, **kwargs)
    assert rv is None
    return f.getvalue()


def test_r1_columns_padded_and_joined():
    cases = [
        ([("alice", "3"), ("bob", "12345")], "alice  3\nbob    12345\n"),
        ([("a", "bb", "ccc"), ("dddd", "e", "f")], "a     bb  ccc\ndddd  e   f\n"),
        ([("x",), ("yyy",)], "x\nyyy\n"),
    ]
    failures = []
    for rows, expected in cases:
        got = render(rows)
        if got != expected:
            failures.append(f"{rows!r}: expected {expected!r}, got {got!r}")
    assert not failures, "\n".join(failures)


def test_r1_cells_converted_with_none_empty():
    got = render([(1, None, 2.5), (True, "x", None)])
    assert got == "1" + " " * 8 + "2.5\nTrue  x\n"


def test_r1_bytes_cells_use_str():
    assert render([(b"x", bytearray(b"y"))]) == "b'x'  bytearray(b'y')\n"


def test_r1_falsy_cells_kept():
    got = render([(0, False, 0.0), ("a", "b", "c")])
    assert got == "0  False  0.0\na  b      c\n"


def test_r1_none_header_cell_empty():
    assert render([("a", "b")], headers=("h", None)) == "h\n-  -\na  b\n"


def test_r1_styled_header_measured_visibly():
    styled = click.style("ab", fg="red")
    got = render([("abcd", "x")], headers=(styled, "h"), color=True)
    assert got == f"{styled}    h\n----  -\nabcd  x\n"


def test_r1_numbers_left_aligned():
    got = render([("alice", 3), ("bob", 12345)], headers=("name", "count"))
    assert got == "name   count\n-----  -----\nalice  3\nbob    12345\n"
    assert render([(1, "a"), (100, "b")]) == "1    a\n100  b\n"


def test_r1_any_sequence_rows():
    assert render([range(3), "abc"]) == "0  1  2\na  b  c\n"
    assert render(["ab"], headers="xy") == "x  y\n-  -\na  b\n"


def test_r1_width_counts_characters():
    assert render([("日本", "x"), ("abc", "y")]) == "日本   x\nabc  y\n"


def test_r1_empty_column_kept_at_width_zero():
    assert render([("a", "", "b"), ("cc", None, "d")]) == "a     b\ncc    d\n"


def test_r1_trailing_spaces_removed():
    assert render([("abc", ""), ("a", "")]) == "abc\na\n"


def test_r1_only_trailing_spaces_removed():
    assert render([("a", "b\t"), ("cc", "d")]) == "a   b\t\ncc  d\n"


def test_r1_generator_rows():
    rows = (row for row in [("x", "y"), ("zz", "w")])
    assert render(rows) == "x   y\nzz  w\n"


def test_r1_ansi_codes_not_counted():
    styled = click.style("ab", fg="red")
    got = render([(styled, "x"), ("abcd", "y")], color=True)
    assert got == f"{styled}    x\nabcd  y\n"


def test_r1_multi_param_ansi_codes_not_counted():
    for styled in (click.style("ab", fg=(255, 0, 0)), click.style("ab", fg=196)):
        got = render([(styled, "x"), ("abcd", "y")], color=True)
        assert got == f"{styled}    x\nabcd  y\n"


def test_r1_cells_use_str_not_format():
    class Cell:
        def __str__(self):
            return "str"

        def __format__(self, spec):
            return "format"

    assert render([(Cell(), "x")]) == "str  x\n"


def test_r1_str_subclass_converted_with_str():
    class Name(str):
        def __str__(self):
            return "shown"

    assert render([(Name("raw"), "x")]) == "shown  x\n"


def test_r1_cell_spaces_kept():
    assert render([("  x", "y"), ("ab", "z")]) == "  x  y\nab   z\n"


def test_r1_falsy_header_cells_kept():
    assert render([("a", "b")], headers=(0, False)) == "0  False\n-  -----\na  b\n"


def test_r1_generator_rows_with_headers():
    rows = (row for row in [("x", "y"), ("zz", "w")])
    assert render(rows, headers=("a", "b")) == "a   b\n--  -\nx   y\nzz  w\n"


def test_r1_width_measured_over_all_rows():
    rows = [("a", "x")] * 120 + [("abcdef", "y")]
    assert render(rows) == "a       x\n" * 120 + "abcdef  y\n"


def test_r1_cell_trailing_spaces_counted():
    assert render([("ab ", "x"), ("a", "y")]) == "ab   x\na    y\n"


def test_r1_combining_marks_counted():
    assert render([("é", "x"), ("a", "y")]) == "é  x\na   y\n"


def test_r1_one_shot_iterable_rows():
    data = [("x", "y"), ("zz", "w")]
    for rows in (iter(data), map(tuple, data), zip(["x", "zz"], ["y", "w"])):
        assert render(rows) == "x   y\nzz  w\n"


def test_r1_non_sgr_ansi_codes_not_counted():
    for code in ("\x1b[1K", "\x1b[?25l"):
        got = render([(f"{code}ab", "x"), ("abcd", "y")], color=True)
        assert got == f"{code}ab    x\nabcd  y\n"


def test_r2_header_and_rule():
    got = render([("alice", "3"), ("bob", "12345")], headers=("name", "count"))
    assert got == "name   count\n-----  -----\nalice  3\nbob    12345\n"


def test_r2_header_wider_than_cells():
    got = render([("a", "1")], headers=("identifier", "n"))
    assert got == "identifier  n\n----------  -\na" + " " * 11 + "1\n"


def test_r2_headers_without_rows():
    assert render([], headers=("a", "bb")) == "a  bb\n-  --\n"


def test_r2_rule_trailing_spaces_removed():
    assert render([("b", "")], headers=("a", "")) == "a\n-\nb\n"


def test_r2_no_headers_no_rows_writes_nothing():
    assert render([]) == ""


def test_r2_empty_headers_still_written():
    assert render([], headers=()) == "\n\n"


def test_r2_rule_keeps_empty_columns():
    got = render([("a", "", "b")], headers=("x", "", "y"))
    assert got == "x    y\n-    -\na    b\n"


def test_r2_header_unstyled_on_terminal():
    f = TerminalIO()
    click.echo_table([("a", "b")], headers=("h", "i"), file=f)
    assert f.getvalue() == "h  i\n-  -\na  b\n"


def test_r3_rejects_wrong_cell_count():
    cases = [
        (
            [("1", "2"), ("3",)],
            ("a", "b"),
            "Row 1 has the wrong number of cells: expected 2, got 1.",
        ),
        (
            [("1", "2")],
            ("a", "b", "c"),
            "Row 0 has the wrong number of cells: expected 3, got 2.",
        ),
        (
            [("1", "2"), ("3", "4"), ("5", "6", "7"), ("8",)],
            None,
            "Row 2 has the wrong number of cells: expected 2, got 3.",
        ),
        (
            [("1",), ("2", "3")],
            ("a", "b"),
            "Row 0 has the wrong number of cells: expected 2, got 1.",
        ),
    ]
    failures = []
    for rows, headers, message in cases:
        try:
            click.echo_table(rows, headers=headers, file=StringIO())
        except ValueError as e:
            if str(e) != message:
                failures.append(f"{rows!r}/{headers!r}: message {str(e)!r}")
        else:
            failures.append(f"{rows!r}/{headers!r}: no ValueError raised")
    assert not failures, "\n".join(failures)


def test_r3_nothing_written_on_error():
    f = StringIO()
    with pytest.raises(ValueError):
        click.echo_table([("1", "2"), ("3",)], headers=("a", "b"), file=f)
    assert f.getvalue() == ""


def test_r3_rejects_extra_cells_with_headers():
    with pytest.raises(ValueError) as exc_info:
        click.echo_table([("1", "2", "3")], headers=("a", "b"), file=StringIO())
    assert str(exc_info.value) == (
        "Row 0 has the wrong number of cells: expected 2, got 3."
    )


def test_r3_rejects_empty_row():
    for headers in (None, ("a", "b")):
        f = StringIO()
        with pytest.raises(ValueError) as exc_info:
            click.echo_table([("1", "2"), (), ("3", "4")], headers=headers, file=f)
        assert str(exc_info.value) == (
            "Row 1 has the wrong number of cells: expected 2, got 0."
        )
        assert f.getvalue() == ""


def test_r3_checks_generator_rows():
    cases = [
        ([("1", "2"), ("3", "4", "5")], ("a", "b"), "expected 2, got 3."),
        ([("1", "2"), ("3",)], ("a", "b"), "expected 2, got 1."),
        ([("1", "2"), ("3", "4", "5")], None, "expected 2, got 3."),
        ([("1", "2"), ("3",)], None, "expected 2, got 1."),
    ]
    for rows, headers, tail in cases:
        f = StringIO()
        with pytest.raises(ValueError) as exc_info:
            click.echo_table((row for row in rows), headers=headers, file=f)
        assert str(exc_info.value) == f"Row 1 has the wrong number of cells: {tail}"
        assert f.getvalue() == ""


def test_r3_empty_first_row_sets_count():
    f = StringIO()
    with pytest.raises(ValueError) as exc_info:
        click.echo_table([(), ("a",)], file=f)
    assert str(exc_info.value) == (
        "Row 1 has the wrong number of cells: expected 0, got 1."
    )
    assert f.getvalue() == ""
    assert render([()]) == "\n"


def test_r3_empty_headers_require_empty_rows():
    f = StringIO()
    with pytest.raises(ValueError) as exc_info:
        click.echo_table([("a", "b")], headers=(), file=f)
    assert str(exc_info.value) == (
        "Row 0 has the wrong number of cells: expected 0, got 2."
    )
    assert f.getvalue() == ""


def test_r4_table_that_fits_is_unchanged():
    got = render([("alpha", "0123456789")], headers=("name", "value"), max_width=17)
    assert got == "name   value\n-----  ----------\nalpha  0123456789\n"


def test_r4_narrows_widest_column():
    got = render([("alpha", "0123456789")], headers=("name", "value"), max_width=16)
    assert got == "name   value\n-----  ---------\nalpha  012345...\n"


def test_r4_narrowing_sequence():
    headers = ("a" * 8, "b" * 4, "c" * 6)
    expected_widths = {
        22: (8, 4, 6),
        21: (7, 4, 6),
        20: (6, 4, 6),
        19: (6, 4, 5),
        18: (5, 4, 5),
        17: (5, 4, 4),
        16: (4, 4, 4),
        15: (4, 4, 3),
        14: (4, 3, 3),
        13: (3, 3, 3),
        12: (3, 3, 3),
        1: (3, 3, 3),
    }
    failures = []
    for max_width, widths in expected_widths.items():
        lines = render([], headers=headers, max_width=max_width).split("\n")
        rule = "  ".join("-" * w for w in widths)
        if len(lines) < 2 or lines[1] != rule:
            failures.append(f"max_width={max_width}: expected rule {rule!r}, got {lines!r}")
    assert not failures, "\n".join(failures)


def test_r4_tie_narrows_rightmost():
    got = render([], headers=("aaaaaa", "bbbbbb"), max_width=11)
    assert got == "aa...  b...\n-----  ----\n"


def test_r4_minimum_width_three():
    got = render([], headers=("abcdefgh", "xy"), max_width=1)
    assert got == "...  xy\n---  --\n"


def test_r4_zero_max_width_narrows():
    assert render([("abcdefgh", "x")], max_width=0) == "...  x\n"


def test_r4_negative_max_width_narrows():
    assert render([("abcdefgh", "x")], max_width=-1) == "...  x\n"


def test_r4_gaps_around_empty_column_counted():
    assert render([("abcdefgh", "", "x")], max_width=13) == "abcdefgh    x\n"
    assert render([("abcdefgh", "", "x")], max_width=12) == "abcd...    x\n"


def test_r4_none_means_no_limit(monkeypatch):
    monkeypatch.setenv("COLUMNS", "40")
    got = render([("y",)], headers=("x" * 200,))
    assert got == "x" * 200 + "\n" + "-" * 200 + "\ny\n"


def test_r4_terminal_exact_fit_unchanged():
    f = TerminalIO()
    click.echo_table(
        [("alpha", "0123456789")], headers=("name", "value"), max_width=17, file=f
    )
    assert f.getvalue() == "name   value\n-----  ----------\nalpha  0123456789\n"


def test_r4_none_means_no_limit_on_terminal(monkeypatch):
    monkeypatch.setenv("COLUMNS", "40")
    f = TerminalIO()
    click.echo_table([("y",)], headers=("x" * 200,), file=f)
    assert f.getvalue() == "x" * 200 + "\n" + "-" * 200 + "\ny\n"


def test_r4_trailing_empty_column_counted():
    assert render([("abcdefgh", "")], max_width=10) == "abcdefgh\n"
    assert render([("abcdefgh", "")], max_width=9) == "abcd...\n"


def test_r4_styled_width_measured_visibly():
    styled = click.style("abcd", fg="red")
    got = render([(styled, "xy")], max_width=8, color=True)
    assert got == f"{styled}  xy\n"


def test_r5_overlong_cell_truncated():
    got = render([("abcdefghij",), ("abc",)], headers=("col",), max_width=6)
    assert got == "col\n------\nabc...\nabc\n"


def test_r5_cell_exactly_column_width_kept():
    got = render([("abcdef",), ("abcdefghij",)], max_width=6)
    assert got == "abcdef\nabc...\n"


def test_r5_truncated_text_keeps_spaces():
    assert render([("ab cdefgh",), ("abcdef",)], max_width=6) == "ab ...\nabcdef\n"


def test_r5_width_three_shows_only_dots():
    assert render([("abcdefgh", "x")], max_width=1) == "...  x\n"


def test_r5_styling_removed_when_truncated():
    long = click.style("abcdefghij", fg="red")
    short = click.style("abc", fg="green")
    got = render([(long,), (short,)], max_width=6, color=True)
    assert got == f"abc...\n{short}\n"


def test_r5_multi_param_styling_removed_when_truncated():
    for fg in ((255, 0, 0), 196):
        long = click.style("abcdefghij", fg=fg)
        assert render([(long,), ("abc",)], max_width=6, color=True) == "abc...\nabc\n"


def test_r5_leading_spaces_kept_when_cut():
    assert render([("   abcdefgh",), ("abcdef",)], max_width=6) == "   ...\nabcdef\n"


def test_r5_exact_width_styled_cell_kept_when_narrowed():
    styled = click.style("abcdef", fg="red")
    got = render([(styled,), ("abcdefghij",)], max_width=6, color=True)
    assert got == f"{styled}\nabc...\n"


def test_r5_styled_header_cut_without_codes():
    header = click.style("abcdefghij", fg="red")
    got = render([("abc",)], headers=(header,), max_width=6, color=True)
    assert got == "abc...\n------\nabc\n"


def test_r6_writes_to_stdout_by_default(capsys):
    rv = click.echo_table([("a", "b")])
    out, err = capsys.readouterr()
    assert (rv, out, err) == (None, "a  b\n", "")


def test_r6_err_writes_to_stderr(capsys):
    click.echo_table([("a", "b")], err=True)
    out, err = capsys.readouterr()
    assert (out, err) == ("", "a  b\n")


def test_r6_styles_stripped_for_non_terminal():
    styled = click.style("ab", fg="red")
    assert render([(styled, "x"), ("abcd", "y")]) == "ab    x\nabcd  y\n"


class TerminalIO(StringIO):
    def isatty(self):
        return True


def test_r6_color_true_keeps_styles():
    styled = click.style("ab", fg="red")
    assert render([(styled, "x")], color=True) == f"{styled}  x\n"


def test_r6_terminal_keeps_styles_by_default():
    styled = click.style("ab", fg="red")
    f = TerminalIO()
    click.echo_table([(styled, "x")], file=f)
    assert f.getvalue() == f"{styled}  x\n"


def test_r6_terminal_stdout_keeps_styles_with_piped_stdin(monkeypatch):
    out = TerminalIO()
    monkeypatch.setattr(sys, "stdin", StringIO())
    monkeypatch.setattr(sys, "stdout", out)
    styled = click.style("ab", fg="red")
    click.echo_table([(styled, "x")])
    assert out.getvalue() == f"{styled}  x\n"


def test_r6_color_false_strips_on_terminal():
    f = TerminalIO()
    click.echo_table([(click.style("ab", fg="red"), "x")], file=f, color=False)
    assert f.getvalue() == "ab  x\n"


def test_r6_file_wins_over_err(capsys):
    f = StringIO()
    click.echo_table([("a", "b")], file=f, err=True)
    out, err = capsys.readouterr()
    assert (f.getvalue(), out, err) == ("a  b\n", "", "")


def test_r6_context_color_honoured():
    styled = click.style("ab", fg="red")
    with click.Context(click.Command("cmd"), color=True):
        assert render([(styled, "x")]) == f"{styled}  x\n"


def test_r6_err_checks_stderr_for_terminal(monkeypatch):
    styled = click.style("ab", fg="red")
    for out_tty, err_tty, expected in (
        (False, True, f"{styled}  x\n"),
        (True, False, "ab  x\n"),
    ):
        out = TerminalIO() if out_tty else StringIO()
        err = TerminalIO() if err_tty else StringIO()
        monkeypatch.setattr(sys, "stdout", out)
        monkeypatch.setattr(sys, "stderr", err)
        click.echo_table([(styled, "x")], err=True)
        assert (out.getvalue(), err.getvalue()) == ("", expected)
