# List group subcommands in registration order

## Context

The Click repository is checked out at `/app` (version 8.5.1). The package
source is in `/app/src/click`. The test suite runs with `python -m pytest`
from `/app`.

## Why

A `click.Group` lists its subcommands sorted by name, in `--help` output and
in shell completion. Authors usually register commands in a deliberate order
(`init`, `build`, `deploy`), and the alphabetical listing scrambles it. The
only way around it today is to subclass `Group` and override
`list_commands`.

## What to build

Change the default so that a group lists its subcommands in the order they
were registered. Add a `sort_commands` option to `Group` that restores the
alphabetical listing. `CommandCollection`, which merges the commands of
several source groups, lists names in the same order it looks them up: its
own commands first, then each source in turn, each name once. Help output
and shell completion both follow the new listing order, because they use
`Group.list_commands`.

```python
import click

@click.group()
def cli():
    pass

@cli.command()
def init(): ...

@cli.command()
def build(): ...

@cli.command()
def deploy(): ...

# cli --help now lists: init, build, deploy (before: build, deploy, init)

@click.group(sort_commands=True)
def tools():
    pass
# tools lists its subcommands sorted by name, as before.
```

## Requirements

**R1. Registration order by default.** `Group.list_commands(ctx)` returns a
`list` of the group's subcommand names in the order each name was first
registered, whether through `Group.add_command` or through the
`Group.command` and `Group.group` decorators. The names are not sorted, and
hidden subcommands are included. A command added under an additional name (for example
`grp.add_command(grp.commands["status"], name="st")`) is listed at the
position where that additional name was registered. The listing always
reflects the current contents of `Group.commands` at the time of the call,
even when the same `Context` is passed again: a new name assigned
directly into that dict is listed after the names already there, and a name
deleted from it is no longer listed.

**R2. Re-registration keeps position.** Registering a command under a name
that is already registered replaces the command stored for that name in
`Group.commands`, and the name keeps its original position in the listing.
This holds whether the name comes from the command itself or from the `name`
argument of `add_command`. It also holds for a sequence passed through the
`commands` argument of `Group` that contains two commands with the same
name: the later command is stored, at the position of the first.

**R3. Constructor order.** Commands passed through the `commands` argument
of `Group` are listed in the given order: a sequence of commands (any
`collections.abc.Sequence`, such as a list, a tuple or a
`collections.UserList`) in sequence order, a mapping of names to commands in
the mapping's iteration order.
Commands registered after construction are listed after them.

**R4. Help follows the order.** The `Commands:` section of a group's
`--help` output, including a `CommandCollection`'s, lists the visible
subcommands in `list_commands` order, so a `CommandCollection`'s help lists
its sources' commands whether or not `sort_commands` is set. Hidden
subcommands stay omitted, including a hidden command registered under an
additional name.

**R5. Completion follows the order.** Shell completion of subcommand names,
as returned by
`click.shell_completion.ShellComplete(cli, {}, prog_name, complete_var).get_completions(args, incomplete)`,
yields the non-hidden names that start with `incomplete` (compared
case-sensitively) in `list_commands` order. A name that only contains
`incomplete` somewhere else is not yielded. A visible command registered
under several names is yielded under each matching name. This applies to
the top-level group, to nested groups, to the sibling subcommands offered
after a subcommand of a chained group, and to a `CommandCollection`.

**R6. The `sort_commands` parameter.** `Group` and `CommandCollection`
accept a `sort_commands` keyword argument. Its default is `False`. The value
is stored on the instance attribute `sort_commands`. The `click.group(...)`
decorator and the `Group.group(...)` decorator accept `sort_commands` and
pass it to the group they create. A group created through `Group.group(...)`
without `sort_commands` gets `False`, whatever the parent's setting, also
when the parent's `group_class` is `type`.

**R7. Sorted listing when enabled.** When `sort_commands` is `True`,
`list_commands` returns all the registered names, hidden ones included,
sorted in ascending order using Python's default string ordering, which
compares by code point (no Unicode normalization). For example
the names `beta`, `alpha`, `Zulu`, `_x`, `alpha2`, `Alpha` are listed as
`Alpha`, `Zulu`, `_x`, `alpha`, `alpha2`, `beta`, `cmd2`, `cmd10`, `cmd1`
are listed as `cmd1`, `cmd10`, `cmd2`, and `a_b`, `ab`, `aB`, `a-b` are
listed as `a-b`, `aB`, `a_b`, `ab`. It is not case-insensitive, and `-` and
`_` are not treated alike. A command registered under an additional name is
sorted by that name, not by the command's own name. Help output and shell
completion follow this sorted order.

**R8. Setting read at listing time.** The `sort_commands` attribute is read
on every `list_commands` call. Assigning to it after construction changes
the next listing, even when the same `Context` is passed again. Setting it back to `False` lists the names in registration
order again, including names registered while it was `True`.

**R9. Non-bool values are rejected.** Creating a `Group` or a
`CommandCollection` with a `sort_commands` value that is not `True` or
`False` raises `TypeError`. This includes `0`, `1`, `None`, `1.0`, lists
and all strings, `'true'` and `'False'` among them. The message is

```
'sort_commands' must be a bool, not '<type>'.
```

where `<type>` is the `__name__` of the value's type. For example
`Group("cli", sort_commands=None)` raises with the message

```
'sort_commands' must be a bool, not 'NoneType'.
```

and `sort_commands=1` raises with the message

```
'sort_commands' must be a bool, not 'int'.
```

**R10. `CommandCollection` order.** When its `sort_commands` is `False`,
`CommandCollection.list_commands(ctx)` returns the collection's own
registered names first, in the collection's own registration order, whenever
they were registered. They are followed by the names of each source. Sources
come in the order they were passed to the constructor's `sources` argument,
then in the order they were added with `add_source`. Each source contributes
every name its own `list_commands` returns, hidden ones included, in that
order, so a source created with `sort_commands=True` contributes its names
sorted.

**R11. `CommandCollection` de-duplication.** A name provided more than once,
by the collection itself and by sources or by several sources, appears
exactly once in `CommandCollection.list_commands`, at the position of its
first occurrence in the order described in R10. Names are compared exactly,
so `Build` and `build` are different names, and so are `foo-bar` and
`foo_bar`, and so are a precomposed `é` and an `e` followed by a combining
accent. Only names are de-duplicated: the same command object provided
under two different names is listed under both. For example, with sources
`[a, b]` where `a` lists `s`, `q` and `b` lists `q`, `c`, `s`, `d`, the
collection lists `s`, `q`, `c`, `d`.

**R12. `CommandCollection` sorting.** When a `CommandCollection`'s
`sort_commands` is `True`, its `list_commands` returns all the de-duplicated
names from R11, hidden ones included, sorted as described in R7, also when
it has no sources.

## Constraints

- Existing behaviour not covered above must keep working, and the existing
  test suite must keep passing with `python -m pytest` from `/app`. The only
  exceptions are existing tests that assert the old alphabetical order of
  subcommands, `tests/test_commands.py::test_auto_shorthelp` and
  `tests/test_shell_completion.py::test_chained`; their old expectation no
  longer holds.
- Use the standard library only. Do not add dependencies.
- Documentation and changelog updates are not required.
