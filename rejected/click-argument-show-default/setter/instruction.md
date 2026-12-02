# Show argument defaults in help when `show_default` is on

## Context

The repository is checked out at `/app`. It is Click, version 8.5.1. The
package source is in `/app/src/click`.

## Why

`Context.show_default` (usually set with
`context_settings={"show_default": True}`) tells Click to print default
values on the help page. Since 8.5, arguments can have a `help` text and get
a row in the `Positional arguments` section, but those rows never show a
default, even when the CLI author turned `show_default` on. An optional
argument's default is therefore invisible exactly where users look for it.

## What to build

Change the default behaviour of argument help rows: when the context's
`show_default` is `True`, the row of an argument that has a default ends
with `[default: <value>]`, formatted the same way as option defaults. The
row comes from `click.Argument.get_help_record(ctx)`, which returns
`(metavar, description)`; only the description changes. Nothing changes
when `show_default` is not `True`, even when the argument has a
`default_map` entry.

```python
@click.command(context_settings={"show_default": True})
@click.argument("src", help="Source path")
@click.argument("dst", default="out")
def cli(src, dst): ...
```

`cli --help` now contains:

```
Positional arguments:
  SRC    Source path
  [DST]  [default: out]
```

Before this change the `[DST]` row had an empty description.

## Requirements

**R1. Default in the argument row.** When `Context.show_default` is `True`,
the description of an argument that has a default ends with
`[default: <value>]`. When the argument has help text, the help text and
the bracket are separated by exactly two spaces:

```
Source path  [default: .]
```

This is the second item returned by `Argument.get_help_record(ctx)` and the
description printed in the `Positional arguments` section of `--help`. The
first item (the metavar, for example `[SRC]`) does not change. A required
argument that has a default (for example `required=True, default="x"`)
shows its default too.

**R2. Argument without help text.** When the argument has no help text
(`help` is `None` or `""`), its description is exactly
`[default: <value>]`, with no leading spaces. A deprecation label counts as
help text: a deprecated argument with no `help` and `default="x"` has the
description:

```
(DEPRECATED)  [default: x]
```

An undocumented argument listed in the `Positional arguments` section (see
the example above) shows `[default: <value>]` as its description. A
default does not make the section appear: as before, the section is
printed only when at least one argument has help text, so a command whose
only argument has `default="."` and no help text still has no
`Positional arguments` section, even though that argument's
`get_help_record(ctx)` description is `[default: .]`.

**R3. Controlled by `Context.show_default`.** The default is added only
when the context's `show_default` is `True`. When it is `None` (the
default) or `False`, the description is the help text alone (or `""`),
exactly as before, even when the context's `default_map` has an entry for
the argument. The setting reaches subcommands the same way it does
for options: a group with `context_settings={"show_default": True}` shows
argument defaults in its subcommands' help, and a subcommand whose own
`context_settings` set `show_default` to `False` shows none. A subcommand
whose own `context_settings` set `show_default` to `True` shows its
argument defaults even when its group does not set `show_default`.

**R4. Which default is shown.** The value is the argument's default for
that context: an entry for the argument's name in the context's
`default_map` takes precedence over the `default=` value (for example
`default="."` with `default_map={"src": "/srv"}` shows `[default: /srv]`).
The argument's name is its declaration lowercased with `-` replaced by
`_`: `argument("SRC")` uses the entry `src` and `argument("src-path")` the
entry `src_path`. The entry is used as it is, even when it is falsy
(`default_map={"src": 0}` shows `[default: 0]`, `""` shows
`[default: ""]`, `False` shows `[default: False]`), and it is shown even
when the argument has no `default=` at all. An entry of `None` also
replaces `default=`, and means there is no default: `default="."` with
`default_map={"src": None}` shows nothing. The `default_map` is the one of the context the help is
built for: for a subcommand `sub` of a group invoked with
`default_map={"sub": {"src": "/srv"}}`, `sub --help` shows
`[default: /srv]`. The default maps of parent contexts are not searched:
when that group is invoked with the top-level `default_map={"src": "/top"}`
and `sub`'s argument has `default="."`, `sub --help` shows
`[default: .]`.

Nothing is added when:

- the argument has no default (`default` not given, or `None`, including
  `nargs=-1` arguments without a default) and no `default_map` entry;
- the default renders as an empty string under R5, whatever the value: for
  example an empty list or tuple (such as `nargs=-1, default=()`), a list
  or tuple whose only item is the empty string (`nargs=-1, default=("",)`),
  or an object whose `str()` returns `""` (alone or as the only item of a
  tuple). This applies to `default_map` entries too: an entry of `[]`,
  `()` or `("",)` shows nothing.

The check is on the rendered text as a whole: `nargs=-1,
default=("", "")` renders as `, ` and shows `[default: , ]`. Every other
default is shown, including falsy values: `0` shows
`[default: 0]`, `0.0` shows `[default: 0.0]`, `False` shows
`[default: False]` and `decimal.Decimal("0")` shows `[default: 0]`. A list
or tuple of falsy items is shown too: `nargs=-1, default=(0,)` shows
`[default: 0]` and `(False, False)` shows `[default: False, False]`.
Empty values that are not lists or tuples render as their `str()` and are
shown: `{}` shows `[default: {}]`, `set()` shows `[default: set()]`,
`frozenset()` shows `[default: frozenset()]` and `range(0)` shows
`[default: range(0, 0)]`. Only the value `None` means no default: the
string `"None"`, or an object whose `str()` is `"None"`, shows
`[default: None]`.

**R5. How the value is rendered.** The value is rendered the same way as an
option default:

- a `list` or `tuple`, including subclasses such as a namedtuple: plain
  `str()` of each item, joined with `", "` (`default=(1, 2)` shows
  `[default: 1, 2]`; `("only",)` shows `[default: only]`; a namedtuple
  `Point(x=1, y=2)` shows `[default: 1, 2]`). The items are not rendered
  with the rules below: a tuple of plain `Enum` members
  `(Color.RED, Color.BLUE)` shows `[default: Color.RED, Color.BLUE]`;
- an `enum.Enum` member, including `IntEnum` and `StrEnum` members and
  members of an enum that also subclasses `str`: the member's name
  (`Color.BLUE` shows `[default: BLUE]`, whatever its value and whatever
  its `str()` returns; a member of `class Mode(str, enum.Enum)` whose value
  is `""` shows its name too). Only enum members are named: another object with a
  `name` attribute, such as `pathlib.PurePosixPath("/srv/data")`, falls
  under the last rule and shows `[default: /srv/data]`;
- a Python function, defined with `def` or `lambda`: the text `(dynamic)`,
  shown as `[default: (dynamic)]`. The function is not called, whether it
  is the `default=` value or the entry in `default_map`. A bound method
  (`obj.method`) is not a function: it falls under the next rule;
- any other callable object (for example a built-in function such as
  `os.getcwd`, a bound method, a `functools.partial` object, or an
  instance of a class with `__call__`), whether it is the `default=` value
  or the entry in `default_map`: `str()` of the object (`os.getcwd` shows
  `[default: <built-in function getcwd>]`);
- the empty string only: `""` (two double-quote characters), shown as
  `[default: ""]`. A string of spaces is not empty: `" "` shows
  `[default:  ]`, and empty bytes `b""` show `[default: b'']`;
- anything else: `str(value)` (`1.5` shows `[default: 1.5]`). Other
  iterables are not joined: `range(3)` shows `[default: range(0, 3)]`,
  `{"k": "v"}` shows `[default: {'k': 'v'}]`, `{"a"}` shows
  `[default: {'a'}]` and `frozenset({"a"})` shows
  `[default: frozenset({'a'})]`. Other mutable sequences are not joined
  either: `collections.deque(["a", "b"])` shows
  `[default: deque(['a', 'b'])]`, `bytearray(b"ab")` shows
  `[default: bytearray(b'ab')]` and `array.array("i", [1, 2])` shows
  `[default: array('i', [1, 2])]`.

## Constraints

- Option help rows, the usage line and the rules for when the
  `Positional arguments` section appears (at least one argument has help
  text) do not change.
- All existing tests must keep passing. Run the suite with
  `python -m pytest` from `/app`.
- Use the standard library only; add no dependencies.
- Documentation and changelog updates are not required.
