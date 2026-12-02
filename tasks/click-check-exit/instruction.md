# Add `Result.check_exit()` to Click's test runner

## Context

The Click repository is checked out at `/app` (Click 8.5.1). The package
source is in `/app/src/click`. The test runner `CliRunner` and its `Result`
class are importable from `click.testing`.

## Why

Tests written with `CliRunner` usually start with
`assert result.exit_code == 0`. When that fails, the assertion shows only two
numbers: the output the command printed and the exception it raised are not
shown, so the developer has to rerun the test with extra prints to learn why
the command failed. A crash with an unexpected exception also exits with
code 1, so `assert result.exit_code == 1` cannot tell a deliberate failure
from a crash.

## What to build

Add a method `check_exit(code=0)` to `click.testing.Result`. It checks that
the command exited with an expected exit code and did not crash with an
unhandled exception. On success it returns the result itself; on failure it
raises `AssertionError` with a message that contains the expected and actual
exit codes, the unhandled exception (if any), and the captured output.

```python
from click.testing import CliRunner

result = CliRunner().invoke(cli, ["--name", "x"]).check_exit()
assert result.output == "Hello x\n"

CliRunner().invoke(cli, ["--bogus"]).check_exit(2)
CliRunner().invoke(cli, ["sync"]).check_exit((0, 3))
```

A failing check for a command that printed `line one` and `line two` and
then exited with code 3:

```text
Expected exit code 0, got 3.
Output:
line one
line two
```

A failing check for a command that printed `hello` and then raised
`ValueError("boom")`:

```text
Expected exit code 0, got 1 from an unhandled exception.
Exception: ValueError('boom')
Output:
hello
```

## Definitions

- An **accepted int** is an instance of `int` that is not a `bool`.
  Instances of other `int` subclasses, such as `IntEnum` members, are
  accepted ints.
- An **unhandled exception** is a value of the result's `exception`
  attribute that is not `None` and is not an instance of `SystemExit`
  (an exception object counts even if it is falsy).
  Exits through `sys.exit()`, `ctx.exit()`, usage errors and other
  `SystemExit` exceptions (including instances of `SystemExit` subclasses)
  are not unhandled exceptions. Any other exception is, including
  `BaseException` subclasses such as `KeyboardInterrupt` and
  `click.exceptions.Exit`, which is not a `SystemExit`.
- A **collection** of codes is an instance of `tuple`, `list`, `set`,
  `frozenset` or `range`, including instances of their subclasses (for
  example a named tuple). No other container type is accepted.

The rules apply to any `Result`, including one created directly with the
`Result(...)` constructor; they use only its `exit_code`, `exception` and
`output` attributes.

## Requirements

**R1. Returns the result.** `Result.check_exit(code=0)` is a new method.
`code` can be passed positionally or by keyword. When the check passes, the
method returns the very same `Result` object it was called on, so it can be
chained after `CliRunner.invoke()`.

**R2. Default expects success.** With no argument, the check passes only
when `exit_code` is `0`. Any other exit code, including a negative one, fails
the check.

**R3. Single expected code.** When `code` is an accepted int, the check
passes only when `exit_code` equals `code` exactly (no modulo-256
wrapping). Any accepted int is allowed, including negative values and
values above 255.

**R4. Several accepted codes.** When `code` is a collection of accepted ints,
the check passes only when `exit_code` is a member of the collection.

**R5. Failure error and headline.** A failing check raises `AssertionError`.
The first line of its message (the headline) is:

```text
Expected exit code <expected>, got <actual>.
```

`<actual>` is `exit_code` in decimal. When `code` is an int, `<expected>` is
that int in decimal. Examples: `Expected exit code 0, got 2.`,
`Expected exit code -1, got 3.`

**R6. Listing several codes.** When `code` is a collection, `<expected>`
lists the distinct members in ascending numeric order. A single distinct
member is written as that number alone. Two or more are written as all
members but the last separated by `, `, then ` or `, then the last member.
Examples, all for exit code 5:

```text
[0]            -> Expected exit code 0, got 5.
(2, 0)         -> Expected exit code 0 or 2, got 5.
[3, 1, 2, 1]   -> Expected exit code 1, 2 or 3, got 5.
range(0, 3)    -> Expected exit code 0, 1 or 2, got 5.
[10, 2, 2, 10] -> Expected exit code 2 or 10, got 5.
```

**R7. Output section.** After the headline (and after the exception line of
R9, when there is one) the message contains a line `Output:` followed by the
result's existing `output` text (standard output and standard error mixed,
as `Result.output` already returns it) with any trailing newline characters
(`\n`) removed.
Nothing else is stripped or changed: leading newlines, inner blank lines,
spaces, tabs, carriage returns (`\r`) and all other characters are kept
exactly as they are in `output`. If removing the trailing newlines leaves an empty string, the section
is the single line `Output: (empty)` instead. The lines of the message are
joined with `\n` and the message does not end with a newline. For example,
a command that printed nothing and exited with code 4 gives exactly:

```text
Expected exit code 0, got 4.
Output: (empty)
```

**R8. Unhandled exception always fails.** When the result has an unhandled
exception, the check fails even if `exit_code` is accepted by `code`. In that
case the headline ends with ` from an unhandled exception.` instead of `.`,
for example:

```text
Expected exit code 1, got 1 from an unhandled exception.
```

A result whose `exception` is a `SystemExit` passes when its exit code is
accepted.

**R9. Exception line.** When the result has an unhandled exception, the
second line of the message is `Exception: ` followed by the `repr()` of the
exception, for example `Exception: ValueError('boom')`. When there is no
unhandled exception, the message has no line starting with `Exception:`.

**R10. Exception chaining.** When the result has an unhandled exception, the
raised `AssertionError` has that same exception object as its `__cause__`.
Otherwise the `AssertionError`'s `__cause__` is `None`.

**R11. Rejects wrong types.** `check_exit` raises `TypeError` when `code` is
neither an accepted int nor a collection, or when `code` is a collection
with a member that is not an accepted int. The message is:

```text
code must be an int or a collection of ints, not '<type>'.
```

Values that are not `int` instances are rejected even when they are
registered as `numbers.Integral` or define `__index__`.

`<type>` is the `__name__` of the actual type of the offending value (not
what its `__class__` attribute reports). For a
collection, the offending value is its first member, in iteration order,
that is not an accepted int; otherwise it is `code` itself. Examples:
`True` gives `not 'bool'`, `"0"` gives `not 'str'`, `0.0` gives
`not 'float'`, `None` gives `not 'NoneType'`, a `dict` gives `not 'dict'`,
an iterator over a list gives `not 'list_iterator'`, `[0, "1", 2.0]` gives
`not 'str'`, and `[[0]]` gives `not 'list'`. The `TypeError` is raised
whatever the result's exit code is (including when the value would compare
equal to it) and whether or not the result has an unhandled exception.

**R12. Rejects empty collections.** `check_exit` raises `ValueError` when
`code` is a collection with no members (for example `[]`, `()`, `set()`,
`frozenset()`, `range(0)` or `range(0, 5, -1)`; `range(5, 0, -1)` is not
empty). The message is:

```text
code must not be empty.
```

The `ValueError` is raised whatever the result's exit code is and whether or
not the result has an unhandled exception.

## Constraints

- All existing behaviour of `CliRunner` and `Result` stays the same, and the
  existing test suite must keep passing. Run it from `/app` with
  `python -m pytest`.
- Use the Python standard library only; add no dependencies.
- Documentation and changelog updates are not required.
