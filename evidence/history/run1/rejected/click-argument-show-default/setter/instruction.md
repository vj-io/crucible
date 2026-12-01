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
when `show_default` is not `True`.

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
the example above) shows `[default: <value>]` as its description.

**R3. Controlled by `Context.show_default`.** The default is added only
when the context's `show_default` is `True`. When it is `None` (the
default) or `False`, the description is the help text alone (or `""`),
exactly as before. The setting reaches subcommands the same way it does
for options: a group with `context_settings={"show_default": True}` shows
argument defaults in its subcommands' help, and a subcommand whose own
`context_settings` set `show_default` to `False` shows none.

**R4. Which default is shown.** The value is the argument's default for
that context: an entry for the argument's name in the context's
`default_map` takes precedence over the `default=` value (for example
`default="."` with `default_map={"src": "/srv"}` shows `[default: /srv]`).
Nothing is added when:

- the argument has no default (`default` not given, or `None`, including
  `nargs=-1` arguments without a default);
- the default renders as an empty string (an empty list or tuple, such as
  `nargs=-1, default=()`).

Every other default is shown, including falsy values: `0` shows
`[default: 0]`, `0.0` shows `[default: 0.0]` and `False` shows
`[default: False]`.

**R5. How the value is rendered.** The value is rendered the same way as an
option default:

- a `list` or `tuple`: `str()` of each item, joined with `", "`
  (`default=(1, 2)` shows `[default: 1, 2]`; `("only",)` shows
  `[default: only]`);
- an `enum.Enum` member: the member's name (`Color.BLUE` shows
  `[default: BLUE]`, whatever its value);
- a Python function, defined with `def` or `lambda`: the text `(dynamic)`,
  shown as `[default: (dynamic)]`. The function is not called;
- any other callable object (for example an instance of a class with
  `__call__`): `str()` of the object;
- the empty string: `""` (two double-quote characters), shown as
  `[default: ""]`;
- anything else: `str(value)` (`1.5` shows `[default: 1.5]`).

## Constraints

- Option help rows, the usage line and the rules for when the
  `Positional arguments` section appears (at least one argument has help
  text) do not change.
- All existing tests must keep passing. Run the suite with
  `python -m pytest` from `/app`.
- Use the standard library only; add no dependencies.
- Documentation and changelog updates are not required.
