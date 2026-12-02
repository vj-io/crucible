# Add `click.echo_table` for aligned table output

## Context

The Click repository is checked out at `/app` at version 8.5.1. The
package source is in `/app/src/click`.

## Why

Command line tools often print lists of records, such as names with sizes
or statuses. Click users pad columns by hand with f-strings today, which
misaligns as soon as a cell is coloured with `click.style` (the escape codes
count as characters) and overflows narrow windows. Click needs a small
helper that aligns columns by what the user sees and can fit a table into a
given width.

## What to build

Add a public function `echo_table`, importable as `click.echo_table`:

```python
click.echo_table(rows, headers=None, max_width=None, file=None, err=False, color=None)
```

It prints `rows` (an iterable of sequences of cells) as a table with
left-aligned columns separated by two spaces, optionally preceded by a
header line and a rule of dashes. When `max_width` is given, a table that
is too wide is narrowed and overlong cells are shortened with `...`.

Example:

```python
click.echo_table([("alice", 3), ("bob", 12345)], headers=("name", "count"))
```

prints

```
name   count
-----  -----
alice  3
bob    12345
```

and

```python
click.echo_table([("alpha", "0123456789")], headers=("name", "value"), max_width=16)
```

prints

```
name   value
-----  ---------
alpha  012345...
```

In the requirements, the **visible width** of a string is its number of
characters after removing ANSI style codes (the codes `click.style` adds
and `click.unstyle` removes).

## Requirements

**R1. Column layout.** `click.echo_table` writes one line per row. `rows`
is any iterable of sequences, including a generator. Every cell is
converted with `str()`, except `None`, which becomes the empty string. Each
column is as wide as the largest visible width of its cells, the header
cell included. In each line every cell is left-aligned and padded with
spaces to its column's width, cells are joined by two spaces, and trailing
spaces are removed from the end of the line. A column whose cells are all
empty has width 0.

**R2. Header and rule.** When `headers` is not `None`, the output starts
with a header line, laid out like a row, followed by a rule line made of
one run of `-` per column, each run as long as the column's width, runs
joined by two spaces, with trailing spaces removed. Both lines are written
even when `rows` is empty. When `headers` is `None`, no header line and no
rule line is written; if `rows` is also empty, nothing at all is written.

**R3. Cell count check.** Every row must have exactly as many cells as
`headers`, or, when `headers` is `None`, as the first row. Otherwise
`ValueError` is raised with this message, where `{index}` is the
zero-based position of the first such row in `rows` (the header is not
counted), `{expected}` the required number of cells and `{count}` the
row's number of cells:

```
Row {index} has the wrong number of cells: expected {expected}, got {count}.
```

For example, `headers=("a", "b")` with rows `[("1", "2"), ("3",)]` raises
`Row 1 has the wrong number of cells: expected 2, got 1.` Nothing is written
when the error is raised.

**R4. Fitting to `max_width`.** The table width is the sum of the column
widths plus 2 for each gap between adjacent columns. When `max_width` is an
`int` and the table width exceeds it, columns are narrowed one character
at a time: each step narrows the currently widest column by one, the
rightmost of them when several are equally wide. Steps repeat until the
table width is at most `max_width`, or until the widest column is 3
characters wide or narrower; in that case the table stays wider than
`max_width`. A table whose width equals `max_width` is unchanged. Padding
and the rule line use the narrowed widths. When `max_width` is `None` (the
default), no narrowing happens, whatever the terminal size.

For example, headers of visible widths 8, 4 and 6 (table width 22) give
column widths 6, 4, 5 with `max_width=19`, widths 4, 4, 3 with
`max_width=15`, and widths 3, 3, 3 for any `max_width` of 13 or less.

**R5. Truncating cells.** A cell, header cells included, whose visible
width exceeds its column's width after narrowing is replaced by its text
with ANSI style codes removed, cut to its first (column width - 3)
characters, followed by `...`. A column of width 3 therefore shows `...`
for such a cell. A cell whose visible width is at most the column width,
including one exactly as wide, is kept unchanged, styling included.

**R6. Output like `echo`.** Each line is written followed by a newline,
exactly as `click.echo` writes text when given the same `file`, `err` and
`color` arguments. Lines go to `file` when it is given, even when
`err=True`; otherwise to stderr when `err=True` and to stdout when not.
ANSI style codes are kept when `color=True` and stripped when
`color=False`; when `color` is `None`, they are kept only if the
destination is a terminal. The function returns `None`.

## Constraints

- All existing behaviour and tests must keep working. Run the suite with
  `python -m pytest` from `/app`.
- Use the standard library only; add no dependencies.
- Documentation and changelog updates are not required.
