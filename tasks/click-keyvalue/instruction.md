# Add a `click.KeyValue` parameter type

## Context

The repository is checked out at `/app`. It is Click, version 8.5.1. The
package source is in `/app/src/click`, and the test suite runs with
`python -m pytest` from `/app`.

## Why

Many command line tools take settings as repeated `KEY=VALUE` items, such as
`--set retries=3 --set region=eu`. Click has no type for this, so every
application writes its own callback to split the text, check the key and
convert the value, usually with inconsistent error messages.

## What to build

Add a public parameter type `click.KeyValue`. It converts one `KEY=VALUE` item
into a `(key, value)` tuple, converting the value with a configurable value
type. Used with `multiple=True`, the command receives a tuple of pairs that
`dict()` turns into a mapping. Already split `(key, value)` pairs, as written
in defaults, are accepted too.

```python
@click.command()
@click.option("--set", "pairs", multiple=True, type=click.KeyValue(int))
def cli(pairs):
    click.echo(dict(pairs))

# cli --set a=1 --set b=2 --set a=3   prints {'a': 3, 'b': 2}
```

In the requirements, "convert" means the type's
`convert(value, param, ctx)` method (called with `None` for `param` and `ctx`
when used directly). Calling the instance, `click.KeyValue()("a=b")`, behaves
the same for non-`None` values, as for every Click type. "The upper-cased
name" means `name.upper()` of the type instance (`KEY=VALUE` by default).

## Requirements

**R1. Public type and name.** `click.KeyValue` is importable from `click` and
is a subclass of `click.ParamType`. Its constructor is
`KeyValue(value_type=None, separator="=")`; both arguments can be given
positionally or by keyword. An instance's `name` attribute is `"key"`, then
the separator exactly as given, then `"value"`: `"key=value"` by default,
`"key:value"` for `separator=":"`, `"key=>value"` for `separator="=>"`,
`"keyASvalue"` for `separator="AS"`.

**R2. Split at the first separator.** A `str` item that contains the separator
is split at the separator's first occurrence. convert returns a `tuple`
`(key, value)`: the key is the text before the separator, with its case kept
(`"Name=alice"` gives `("Name", "alice")`), and the value is the text after it. The value may contain the separator again (`"a==b"` gives
`("a", "=b")`, `"url=http://h/?a=1"` gives `("url", "http://h/?a=1")`) and
may be empty (`"key="` gives `("key", "")`).

**R3. Key whitespace stripped, value kept.** Leading and trailing whitespace
(every character for which `str.isspace()` is true, such as spaces, tabs,
newlines and carriage returns) is removed from the key; whitespace inside the
key is kept, and no other character is removed (`"﻿k=v"` and
`"​k=v"` keep the U+FEFF and U+200B in the key). The value text is not
stripped or otherwise changed before value conversion, whatever the value
type and also for a pair (R9): `" name = alice "` gives
`("name", " alice ")`, `"key=  "` gives `("key", "  ")`, `("k", " v ")` gives
`("k", " v ")`, and `KeyValue(click.Choice(["eu", "us"]))` rejects
`"region= eu"`.

**R4. Missing separator rejected.** A `str` item that does not contain the
separator (including the empty string and a string of only whitespace, such
as `"   "`) raises `click.BadParameter`. Its
`message` is `{value!r} is not in {NAME} format.`, where `NAME` is the
upper-cased name. Examples:

```
'abc' is not in KEY=VALUE format.
'' is not in KEY=VALUE format.
'a=b' is not in KEY:VALUE format.
```

(the last one for `separator=":"`). The whole name is upper-cased, separator
included: for `separator="as"` the message ends `is not in KEYASVALUE format.`

**R5. Empty key rejected.** If the key is empty after stripping, convert
raises `click.BadParameter` with the message `{value!r} has an empty key.`,
where `value` is the original input as passed to convert. Examples:

```
'=x' has an empty key.
'=' has an empty key.
'  =x' has an empty key.
```

**R6. Value conversion with `value_type`.** `value_type` accepts anything the
`type` argument of a Click parameter accepts: a Python type such as `int`,
`float`, `bool` or `str`, or a `ParamType` instance such as `click.INT`,
`click.Choice([...])` or `click.IntRange(0, 5)`. The value is converted with
that type: `KeyValue(int)` converts `"n=3"` to `("n", 3)` and `KeyValue(bool)`
converts `"debug=yes"` to `("debug", True)`. With the default `None` the value
is converted as by `click.STRING`, so it is always a `str`, also for a pair
whose value is not a `str` (R9): `("a", 1)` gives `("a", "1")`. The key is
always a `str` and is never converted. The value type is given the `param`
and `ctx` that convert received, also for a pair (R9) such as a default, so
it behaves as it would as the option's own type: with a command whose
`token_normalize_func` is `str.lower`, `KeyValue(click.Choice(["eu", "us"]))`
accepts `--set region=EU` and a default `("region", "EU")` as
`("region", "eu")`.

**R7. Value errors name the key.** If the value type rejects the value with
`click.BadParameter`, convert raises `click.BadParameter` whose message is
`Invalid value for key {key!r}: {message}`, where `key` is the stripped key
and `message` is the `message` of the value type's error. Examples:

```
Invalid value for key 'n': 'x' is not a valid integer.
Invalid value for key 'level': 9 is not in the range 0<=x<=5.
```

(`KeyValue(int)` with `"n=x"` or `" n =x"`, and `KeyValue(click.IntRange(0, 5))`
with `"level=9"`). This applies to pairs (R9) as well, and on the command
line, where the value type's error already names the option: `--set n=x`
with `KeyValue(int)` prints
`Invalid value for '--set': Invalid value for key 'n': 'x' is not a valid integer.`

**R8. Configurable separator.** `separator` is any non-empty `str`, including
multi-character strings and whitespace such as `" "`. It is matched as plain,
case-sensitive text, never as a pattern, so `"."` and `"+"` mean those
characters, `"as"` does not match `"AS"`, and `" "` matches only a single
space, not a tab or a run of spaces. Items are split at its first occurrence:
`KeyValue(separator=":")` converts `"host:example.com:8080"` to
`("host", "example.com:8080")`; `KeyValue(separator="=>")` converts
`"a=>b=>c"` to `("a", "b=>c")` and `"x=y=>z"` to `("x=y", "z")`;
`KeyValue(separator=" ")` converts `"a  b"` to `("a", " b")` and rejects
`"a\tb"` as in R4. An empty
separator makes the constructor raise `ValueError` whose text is:

```
'separator' must not be empty.
```

**R9. Already split pairs.** A `tuple` or `list` (an instance of either,
subclasses such as a namedtuple included) of exactly two items whose first
item is a `str` is accepted as an already split `(key, value)` pair. Its
key is stripped and checked as in R3 and R5 (the R5 message uses the repr of
the whole pair, for example `('', '1') has an empty key.`), its value is
converted with `value_type` without any splitting, also when the value is not
a `str` (`(" a ", "b=c")` gives `("a", "b=c")`, and
`KeyValue(click.IntRange(0, 5))` rejects `("l", 9)` as in R7), and the result
is always a plain `tuple`, also for a `list` or subclass input. Any other
non-`str` value, such as `None`, an `int`, a `bytes` object, a `dict`, a pair
whose first item is not a `str` (a `bytes` key such as `(b"a", "1")`
included), a `tuple` or `list` of another length, or another sequence such as
a `collections.deque` or `collections.UserList`, raises
`click.BadParameter` with the R4 message built from the value's repr, for
example:

```
5 is not in KEY=VALUE format.
(1, 'x') is not in KEY=VALUE format.
```

**R10. Repeated option collects pairs.** On an option declared with
`multiple=True`, the command receives a `tuple` of `(key, value)` tuples in
command line order, with repeated keys kept, so `dict()` of it holds the last
value given for a key. `--set a=1 --set b=2 --set a=3` with `KeyValue(int)`
gives `(('a', 1), ('b', 2), ('a', 3))`. When the option is not given, the
command receives `()`. An invalid item makes the command exit with status 2
and print Click's usual usage error, for an option named `--set`:

```
Invalid value for '--set': 'oops' is not in KEY=VALUE format.
```

**R11. Defaults.** The `default` of a `multiple=True` option may be a list
mixing `KEY=VALUE` strings and `(key, value)` pairs (tuples or lists). When the
option is not given, every item is converted as described above, including
`value_type` conversion: `default=["a=1", ("b", "2"), ["c", 3]]` with
`KeyValue(int)` gives `(('a', 1), ('b', 2), ('c', 3))`. Values given on the
command line replace the default entirely. The `default` of an option without
`multiple` may be a single pair: `default=("n", "5")` with `KeyValue(int)`
gives `('n', 5)`.

**R12. Help metavar.** In `--help` output, an option using the type shows the
upper-cased name as its metavar, with nothing appended, also with
`multiple=True` and also when the value type has a metavar of its own: for
example `--set KEY=VALUE`, `--set KEY:VALUE` with `separator=":"`,
`--set KEYASVALUE` with `separator="as"`, and `--set KEY=VALUE` for
`KeyValue(click.Choice(["eu", "us"]))`.

## Constraints

- All existing behaviour and existing tests keep working. Run the suite with
  `python -m pytest` from `/app`.
- Standard library only; add no dependencies.
- Documentation and changelog entries are not required.
