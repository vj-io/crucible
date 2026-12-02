# Add `unique=True` to reject repeated values of a `multiple` option

## Context

The Click repository (version 8.5.1) is checked out at `/app`. The package
source is in `/app/src/click`, and the test suite runs with
`python -m pytest` from `/app`.

## Why

An option declared with `multiple=True` collects every occurrence into a
tuple and silently keeps repeats, so `--tag a --tag a` gives `('a', 'a')`.
For many CLIs a repeated value is a user mistake (the same tag, host or file
twice), and today every command has to write its own callback to detect it
and produce a sensible error.

## What to build

Add a new keyword argument `unique` to `click.Option` (and therefore to the
`click.option` decorator). It is off by default. When it is on, a
`multiple=True` option checks its converted value and fails with a normal
Click usage error if any value appears more than once. The check works on
the option's final value, so values that arrive from an environment
variable, `default_map` or `default` are checked the same way as values typed
on the command line.

```python
@click.command()
@click.option("--tag", multiple=True, unique=True, envvar="TAGS")
def cli(tag):
    click.echo(repr(tag))
```

```text
$ cli --tag a --tag b
('a', 'b')
$ cli --tag a --tag b --tag a
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Invalid value for '--tag': Value 'a' was given more than once.
$ TAGS="x y x" cli
...
Error: Invalid value for '--tag': Value 'x' was given more than once.
```

## Requirements

**R1. `unique` parameter.** `click.Option` and `click.option` accept a
keyword argument `unique` of type `bool`, defaulting to `False`. The option
stores it in the public attribute `unique` (`Option.unique` is `True` or
`False`). With `unique=False`, given explicitly or by default, a
`multiple=True` option keeps repeated values exactly as it does today.
Adding `unique` does not move any existing parameter of `click.Option`:
arguments passed by position bind to the same parameters as before (for
example, `click.Option(["--tag"], True)` still sets `show_default`).

**R2. Requires `multiple`.** Creating an option with `unique=True` that does
not have `multiple=True` raises `TypeError` at creation time (including when
`@click.option` creates it), with exactly this message:

```text
'unique' is only valid with 'multiple'.
```

This also applies to an option with `nargs` greater than 1, a flag
(`is_flag=True`) or a `count=True` option, when it does not have
`multiple=True`. `unique=False` is accepted on any option. Every option with
`multiple=True` accepts `unique=True`, including a flag
(`is_flag=True, multiple=True`, where `--v --v` reports `True`), a flag with a
non-boolean `flag_value` (with `flag_value="x"`, `--v` gives `('x',)` and
`--v --v` reports `'x'`) and an option with a `prompt`.

**R3. Repeated value rejected.** When the value of a `unique=True` option
contains the same value more than once, processing fails with a
`click.BadParameter` raised for that option, whose message is:

```text
Value <value> was given more than once.
```

`<value>` is Python's `repr()` of the offending value, in full however long
it is, so `it's` is shown as `"it's"`, `a\b` as `'a\\b'` and `café` as
`'café'`. Every value is checked, however many there are. The offending
value is the first value, scanning the values from left to right, that is
equal to a value before it.
For example, `--tag a --tag b --tag c --tag b --tag a` reports `'b'`, and
`--tag x --tag y --tag y --tag x` reports `'y'`. The message shows that later
value itself, not the earlier value it equals; the two can differ (with
`type=float`, `--x 0 --x -0` reports `-0.0`, and `--x -0 --x 0` reports
`0.0`).

Because it is an ordinary `BadParameter` for the option, Click reports it
like any other invalid value: the command does not run, the exit code is 2,
and `format_message()` / the printed error use the usual
`Invalid value for <hint>: ` prefix, where `<hint>` names the option the same
way other invalid-value errors do (for example `'--tag'`, or
`'-t' / '--tag'` for an option declared as `"-t", "--tag"`):

```text
Error: Invalid value for '--tag': Value 'a' was given more than once.
```

When no value repeats, the option's value is unchanged: the tuple of values
in the order they were given, or `()` when none were given.

**R4. Compared after conversion.** Values are compared with `==` after type
conversion, and `<value>` in the message is the converted value. For an
`int` option, `1`, `01` and `+1` are the same value (reported as `1`), while
`1` and `10` are different. For a case-insensitive `click.Choice`, `RED` and
`red` are the same value (reported as the choice, `'red'`). For a `float`
option, `0` and `-0` are the same value, `1.0` and `1.0000000001` are
different, and `--x nan --x nan` succeeds with `(nan, nan)` because `nan` is
not equal to `nan`. Strings are compared exactly, with no case folding,
whitespace stripping or Unicode normalization: `a`, `A` and `a ` are three
different values, and so are `café` spelled with a precomposed `é` and
`café` spelled with `e` and a combining accent. Converted values need not be
hashable: a custom type that converts each value to a `list` works, a
repeated list is reported as, say, `['a', 'b']`, and lists are still
compared with `==` (`[1]` and `[1.0]` are the same value). When the
option takes several values per occurrence (`nargs` greater than 1, or a
tuple `type` such as `(str, int)`), each converted tuple is one value,
compared as a whole: with `nargs=2`, `a b` and `b a` are different, and a
repeated `a b` is reported as `('a', 'b')`; with `type=(str, int)`, `x 1`
and `x 01` are both `('x', 1)`, while `x 1` and `x 2` are different.

**R5. Every value source.** The check applies to the option's final value
whatever its source: the command line, an environment variable (an explicit
`envvar`, or one derived from `auto_envvar_prefix`), the context's
`default_map`, or the option's `default`. For example, `TAGS="a b a"` with
`envvar="TAGS"`, `default_map={"tag": ["q", "r", "q"]}`, or
`default=["d", "e", "d"]` each fail with the R3 error when the command line
gives no `--tag`. This includes the default that `Context.invoke` fills in
when it invokes a command without a value for the option: invoking a
command whose option has `default=["d", "e", "d"]` that way fails with the
R3 error (exit code 2 from the outer command). A source that Click does not use, because a
higher-priority source supplied the value, is not checked: `--tag a` on the
command line with `TAGS="a a"` in the environment succeeds with `('a',)`,
and with `default_map={"tag": ["q", "q"]}`, `--tag a` succeeds with `('a',)`
and `TAGS="b c"` succeeds with `('b', 'c')`.

**R6. Before the callback.** The check runs before the option's `callback`.
When the check fails, the callback is not called. When it passes, the
callback receives the converted tuple (for example `(3, 1)` for
`--n 3 --n 1` with `type=int`). The callback's return value is not checked:
whatever it returns, even a tuple with repeats, becomes the option's value
unchanged (a returned `list` stays a `list`, and `None` stays `None`).

## Constraints

- Every existing test must keep passing. Run the suite with
  `python -m pytest` from `/app`.
- Options that do not pass `unique` must behave exactly as before.
- Standard library only; do not add dependencies.
- Documentation and changelog updates are not required.
