# Add `default_from` to Click parameters

## Context

The Click repository is checked out at `/app` (version 8.5.1). The package
source is in `/app/src/click`. The test suite runs with `python -m pytest`
from `/app`.

## Why

A common command-line pattern is "this option defaults to whatever that other
parameter resolved to": `--dest` defaults to the source path, `--trace`
follows `--debug`, `--log-level` follows `--level`. Today a Click user has to
leave the option at `None` and patch it up inside the command callback, which
loses type conversion, validation, callbacks, prompts and the parameter
source.

## What to build

Add a `default_from` keyword argument to `click.Parameter`, and therefore to
`click.Option`, `click.Argument`, `@click.option` and `@click.argument`. It
names another parameter of the same command by its `Parameter.name`. When the
parameter gets no value of its own from the command line, an environment
variable or `Context.default_map`, it takes the final value of the named
parameter, ahead of its own `default`. Everything else about the parameter
(type conversion, callback, `required`, prompts, `Context.get_parameter_source`)
keeps working on that value.

```python
@click.command()
@click.argument("src")
@click.option("--dest", default_from="src")
def copy(src, dest):
    click.echo(f"{src} -> {dest}")
```

`copy a.txt` prints `a.txt -> a.txt`; `copy a.txt --dest b.txt` prints
`a.txt -> b.txt`.

In the requirements, the parameter that has `default_from` set is the
*dependent* parameter, and the parameter it names is the *referenced*
parameter. A value is *derived* when the dependent parameter takes it from the
referenced parameter.

## Requirements

**R1. `default_from` keyword.** `click.Parameter` accepts a keyword argument
`default_from` of type `str | None`, default `None`. `click.Option`,
`click.Argument`, `@click.option` and `@click.argument` accept it as well. The
value is stored unchanged on the parameter's `default_from` attribute (no
stripping or other normalisation), which is `None`
when the keyword is not given. An instance of a `str` subclass (for example an
`enum.StrEnum` member) is stored as that same object, not converted to a plain
`str`. A parameter with `default_from=None` behaves exactly as before.
Parameters that have no `default_from` and are not named by one keep their
usual processing order relative to each other (command-line order, eager
parameters first, an option given more than once counted at its first
occurrence), and so their usual callback order, also in a command where
other parameters use `default_from`.

**R2. Derived value.** When a dependent parameter gets no value from the
command line, from an environment variable, or from `Context.default_map`, its
value is the final value of the parameter of the same command whose
`Parameter.name` equals `default_from`. The final value is the one the
referenced parameter ends up with after its own type conversion and its own
callback, whatever its source: the command line, an environment variable
(`envvar=` or `auto_envvar_prefix`), `Context.default_map`, its `default`
(a callable default is called), or a prompt. Options and arguments can both be
referenced parameters, and both can be dependent parameters. Boolean flags work
too: a `--trace/--no-trace` flag with `default_from="debug"` is `True` when
`--debug` is passed and `False` when it is not.

**R3. Parameter source.** When a dependent parameter's value is derived,
`Context.get_parameter_source(name)` returns `ParameterSource.DEFAULT`
(importable from `click.core`) for it. The source recorded for the referenced
parameter is not changed.

**R4. Own default.** A derived value takes precedence over the dependent
parameter's own `default`. The own `default` (called if it is callable) is used
only when the referenced parameter's final value is `None`. If the dependent
parameter has no `default` either, its value is `None`, and a dependent
parameter with `required=True` fails with Click's usual missing-parameter usage
error (exit code 2, for example `Missing option '--dest'`). An argument with
`default_from` and no `default` is required as usual (`default_from` does not
count as a default): `click.Argument(["dest"], default_from="src")` fails with
`Missing argument 'DEST'` (exit code 2) when the derived value is `None`, and
takes the derived value otherwise. Falsy values are
values, not `None`: any referenced value other than `None`, including `0`,
`""`, `False`, `()` and an empty `list`, `dict` or `set` (for example returned
by the referenced parameter's callback), is used as the derived value, not
replaced by the own `default`.

**R5. Explicit sources win.** A value for the dependent parameter itself takes
precedence over `default_from` when it comes from the command line, from its
environment variable (given with `envvar=` or built from
`auto_envvar_prefix`), or from a `Context.default_map` entry under its own
name. Its source is then `ParameterSource.COMMANDLINE`,
`ParameterSource.ENVIRONMENT` or `ParameterSource.DEFAULT_MAP` as usual. This
holds whatever the order of options on the command line. An option with
`prompt` that has such a `Context.default_map` entry still prompts as Click
usually does, and the prompt offers the `default_map` value, not the derived
value, as its default (`Dest [m]: ` for `default_map={"dest": "m"}`). This
also holds for an entry whose value is `None`: with `default_map={"dest": None}`
such a prompt offers no default (`Dest: `), not the derived value.

**R6. Own type and callback.** The derived value goes through the dependent
parameter's own type conversion and callback, the same way a default does. For
example, an `int` value `5` taken by a `type=str` option becomes the string
`"5"`; `"7"` taken by a `type=int` option becomes the integer `7`; `3` taken by
a `type=float` option becomes `3.0`. A boolean flag converts it with its own
boolean type, not with Python's `bool()`: the string `"no"` or `"0"` taken by a
`--trace/--no-trace` flag becomes `False`, and `"maybe"` is rejected as
described next. If the dependent parameter's type rejects
the derived value, the command fails with Click's usual invalid-value usage
error (exit code 2, output containing `Invalid value for '--dest'` for an
option named `--dest`). For a `multiple=True` dependent parameter the derived
value is converted the way a default for it is: a tuple or list is converted
item by item (`("1", "2")` taken by a `type=int, multiple=True` option becomes
`(1, 2)`; a list such as `["1", "2"]` returned by the referenced parameter's
callback gives the same `(1, 2)`), and a single string or a single value that
is not iterable (such as the `int` `5`) is not wrapped in a tuple but rejected
with that invalid-value usage error. The dependent parameter's callback receives the
derived value after conversion, and the callback's return value becomes the
parameter's value.

**R7. Processing order.** A dependent parameter is processed after every
parameter it takes its default from, directly or through a chain (`a` takes
its default from `b`, `b` from `c`). This holds whatever the declaration order
of the parameters, the order on the command line, and even when the dependent
parameter is `is_eager=True` and the referenced one is not. The referenced
parameter's callback therefore runs before the dependent parameter's callback.
This also holds when the dependent parameter has its own value on the command
line: with `--dest y --src x`, the callback of `--src` still runs first. When
several parameters share the referenced name (for example the options of a
feature-switch group), the dependent parameter is processed after all of them
and takes the final value of that name.
In a chain each link follows R2 to R6: with `a` from `b` and `b` from `c`,
passing only `--c v` gives `a == b == c == "v"`, and passing only `--b w`
gives `a == "w"`, `b == "w"`, `c is None`.

**R8. Invalid `default_from` rejected.** Constructing a parameter whose
`default_from` is neither `None` nor a non-empty `str` (for example `1`,
`b"src"`, `["src"]` or `""`) raises `TypeError` with exactly this message:

```
'default_from' must be a non-empty string or None.
```

Any other `str` is accepted, including a whitespace-only string such as
`"   "` and an instance of a `str` subclass such as an `enum.StrEnum` member.

**R9. Self-reference rejected.** Constructing a parameter whose `default_from`
equals its own `Parameter.name` raises `ValueError` with exactly this message,
where `<name>` is the parameter's `Parameter.name` (for example `out_file` for
`click.Option(["-o", "--out-file"])`):

```
Parameter '<name>' cannot take its default from itself.
```

The message always shows the parameter's own `Parameter.name`, also when
`default_from` is a `str` subclass instance equal to it, such as an
`enum.StrEnum` member whose value is `"dest"` on an option named `dest`
(`Parameter 'dest' cannot take its default from itself.`).

Only the exact `Parameter.name` counts: for `click.Option(["-o", "--out-file"])`
the values `"out-file"`, `"--out-file"` and `"-o"` are not self-references.
Such a parameter is constructed, and the command then fails when it parses its
arguments with the unknown-name error of R10.

**R10. Unknown name rejected.** `default_from` is matched exactly against the
`Parameter.name` of the command's parameters: an option string such as
`"--src"` or a name in a different case such as `"SRC"` does not match a
parameter named `src`. Every parameter of the command counts, including one
with `expose_value=False`. If no parameter of the command matches, constructing
the parameter and the command still succeeds, but `ValueError` is raised when
the command parses its arguments (`Command.make_context`, `Command.main`,
`click.testing.CliRunner.invoke`), also when the only argument is `--help`,
and also when the dependent parameter gets a value of its own from the command
line, an environment variable or `Context.default_map`. This applies to
arguments as well as options, and also when the context parses with
`resilient_parsing=True` (as it does during shell completion).
The message is exactly, with `<name>` the dependent parameter's name and
`<ref>` the `default_from` value:

```
Parameter '<name>' takes its default from '<ref>', but the command has no parameter named '<ref>'.
```

**R11. Cycles rejected.** A parameter lies on a cycle when following
`default_from` references from it leads back to its own name (for example `a`
from `b` and `b` from `a`). When several parameters share a name, following a
reference to that name continues from each of them: with `a` (from `mode`), an
option `--x` named `mode` (from `a`) and an option `--y` named `mode` declared
in that order, `a` lies on a cycle. If any parameter of the command lies on a cycle,
`ValueError` is raised when the command parses its arguments, even if every
parameter has a value on the command line. The message is exactly:

```
Circular 'default_from' reference involving parameter '<name>'.
```

`<name>` is the `Parameter.name` of the first parameter, in the command's
parameter order (`Command.params`), that lies on a cycle; the command-line
order and `is_eager` do not change which name is reported. A parameter that only
points into a cycle does not lie on it: with parameters declared in the order
`c` (from `a`), `b` (from `a`), `a` (from `b`), the name in the message is `b`.

**R12. Prompt default.** When an option with `prompt` and `default_from`
prompts because it got no value from the command line, an environment variable
or `Context.default_map`, the prompt offers the derived value as its default:
for an option `--dest` with `prompt=True`, `default="own"` and
`default_from="src"`, running with `--src x` shows `Dest [x]: `, and an empty
answer gives `dest == "x"`. A typed answer is used as usual. When the
referenced value is `None`, the prompt offers the option's own default
(`Dest [own]: `). A boolean flag's yes/no confirmation prompt follows the
derived value the same way: a `--trace/--no-trace` flag with `prompt=True`,
`default=True` and `default_from="debug"` shows `Trace [Y/n]: ` when `--debug`
is passed and `Trace [y/N]: ` when it is not, and an empty answer gives `True`
and `False` respectively. When the referenced value is `None`, the confirmation
uses the flag's own default (`Trace [Y/n]: ` for `default=True`,
`Trace [y/N]: ` for `default=False`), and an empty answer gives that default.

## Constraints

- Every existing test must keep passing. Run the suite with `python -m pytest`
  from `/app`.
- Use the standard library only; add no dependencies.
- Parameters without `default_from` must keep their current behaviour,
  including processing order and callback order.
- Documentation and changelog updates are not required.
