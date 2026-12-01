# Add a `ByteSize` parameter type to Click

You are working in a checkout of [Click](https://github.com/pallets/click)
at `/app` (version 8.5.1). The package source is in `/app/src/click`.

Command line tools often take sizes such as `--max-upload 10MB` or
`--cache 1.5GiB`. Click has parameter types for numbers, paths and dates,
but none for sizes, so every project writes its own parser. Add one.

## What to build

Add a parameter type `click.ByteSize` that converts a human-readable size
into an exact `int` number of bytes.

```python
import click

@click.command()
@click.option("--limit", type=click.ByteSize(max="1GiB"), default="64MiB")
def cli(limit):
    click.echo(limit)  # an int: 67108864 by default
```

## Requirements

**R1. Public API.** `ByteSize` is importable from the top-level `click`
package, is a subclass of `click.ParamType`, and has `name = "bytesize"`.
Its constructor is `ByteSize(min=None, max=None)`.

**R2. Plain byte counts.** A bare number is a number of bytes. So is a
number followed by the unit `B`. `"1024"` → `1024`, `"7B"` → `7`.

**R3. Units.**

| Unit (and short form) | Multiplier |
| --- | --- |
| `B` or no unit | 1 |
| `KB` (`K`) | 1000 |
| `MB` (`M`) | 1000² |
| `GB` (`G`) | 1000³ |
| `TB` (`T`) | 1000⁴ |
| `KiB` | 1024 |
| `MiB` | 1024² |
| `GiB` | 1024³ |
| `TiB` | 1024⁴ |

No other units are accepted. The binary units have no short form: `10Ki`
is invalid.

**R4. Case and whitespace.** Units are matched without regard to case
(`5kb`, `5Kb` and `5KB` are the same; so are `5kib` and `5KIB`).
Whitespace is allowed before the number, after the unit, and between the
number and the unit (`"  5 MB  "`). Whitespace is not allowed anywhere
else.

**R5. Numbers and exactness.** The number is one or more ASCII digits
(`0` to `9`), optionally followed by `.` and one or more ASCII digits.
Nothing else is a number: no sign, no exponent, no digit separators, no
leading or trailing bare dot, no other bases, no non-ASCII digits.

The result must be exact. `"4.35MB"` is `4350000` and `"1.1TB"` is
`1100000000000`, with no floating point rounding. A size that is not a
whole number of bytes is invalid rather than rounded: `"1.5KB"` is `1500`,
but `"1.5B"` and `"0.0001KB"` are invalid. The returned value is always of
type `int`, and sizes are not limited to what a float can represent.

**R6. Invalid values.** Any string that does not fit the rules above is
invalid, including the empty string and a unit with no number. Report an
invalid value through the parameter type's normal failure mechanism (so it
raises `click.BadParameter`) with exactly this message, where `{value!r}`
is the `repr` of the value as it was passed in:

```
{value!r} is not a valid byte size.
```

**R7. Non-string input.** A non-negative `int` is returned unchanged.
`bool` values, negative ints, and values of any other type are invalid,
with the same message as R6. That includes every `float` (even a whole one
such as `2.0`), `None`, `bytes`, and containers.

**R8. Bounds.** `min` and `max` are each `None`, an `int` number of bytes,
or a string in the size syntax above. Both bounds are inclusive.

- They are stored on the instance as `.min` and `.max`, as `int` byte
  counts, or `None` when not given.
- A bound that is not itself a valid size (by the rules R2 to R7), or a
  `min` greater than `max`, raises `ValueError` when the type is
  constructed. `min` equal to `max` is allowed.
- A valid size outside the bounds fails like R6, but with one of these
  messages, where `{min}` and `{max}` are the bounds in bytes:

```
{value!r} is smaller than the minimum of {min} bytes.
{value!r} is larger than the maximum of {max} bytes.
```

**R9. Introspection.** `to_info_dict()` returns the standard parameter
type entries plus `"min"` and `"max"` (the stored `int` or `None`).
`repr()` of an instance is `ByteSize(min=<min>, max=<max>)` using the
`repr` of the stored bounds, for example `ByteSize(min=1000, max=None)`.

**R10. Use as an option or argument type.** The type works anywhere a
Click parameter type does. String defaults are converted like command line
values. A bad value makes the command exit with Click's usual usage error
(exit code 2, `Invalid value for '--limit': ...` followed by the message
above). In `--help` output the option is shown with the metavar
`BYTESIZE`, which is what Click derives from the type's name.

## Constraints

- Do not change the behaviour of anything that exists today. The existing
  test suite in `/app/tests` must keep passing. Run it with
  `python -m pytest` from `/app`.
- Use only the Python standard library.
- You do not need to add documentation or a changelog entry.
