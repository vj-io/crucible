import click
from click import Command
from click import CommandCollection
from click import Context
from click import Group
from click.shell_completion import ShellComplete
from click.testing import CliRunner


def _names(group):
    return group.list_commands(Context(group))


def _help_commands(cli):
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    assert "Commands:\n" in result.output, result.output
    section = result.output.split("Commands:\n", 1)[1]
    return [line.split()[0] for line in section.splitlines() if line.strip()]


def _complete(cli, args, incomplete):
    comp = ShellComplete(cli, {}, cli.name, "_CLICK_COMPLETE")
    return [c.value for c in comp.get_completions(args, incomplete)]


def _group(*names, **kwargs):
    grp = Group("cli", **kwargs)
    for name in names:
        grp.add_command(Command(name))
    return grp


def test_r1_add_command_order():
    grp = _group("zeta", "alpha", "mid", "beta")
    rv = _names(grp)
    assert type(rv) is list
    assert rv == ["zeta", "alpha", "mid", "beta"]


def test_r1_decorator_order():
    @click.group()
    def cli():
        pass

    @cli.command()
    def sync():
        pass

    @cli.group()
    def remote():
        pass

    @cli.command("add")
    def add_cmd():
        pass

    @cli.command()
    def commit():
        pass

    assert _names(cli) == ["sync", "remote", "add", "commit"]


def test_r1_new_alias_name_appended():
    grp = _group("status", "add")
    grp.add_command(grp.commands["status"], name="st")
    grp.add_command(Command("branch"))
    assert _names(grp) == ["status", "add", "st", "branch"]


def test_r2_reregistration_keeps_position():
    grp = _group("push", "init", "clone")
    replacement = Command("init", help="new")
    grp.add_command(replacement)
    assert _names(grp) == ["push", "init", "clone"]
    assert grp.commands["init"] is replacement


def test_r2_reregistration_under_explicit_name():
    grp = _group("push", "init", "clone")
    grp.add_command(Command("other"), name="push")
    assert _names(grp) == ["push", "init", "clone"]


def test_r3_sequence_order():
    grp = Group(
        "cli", commands=[Command("zeta"), Command("alpha"), Command("mid")]
    )
    assert _names(grp) == ["zeta", "alpha", "mid"]


def test_r3_mapping_order():
    grp = Group(
        "cli",
        commands={"zeta": Command("zeta"), "alpha": Command("x"), "mid": Command("y")},
    )
    assert _names(grp) == ["zeta", "alpha", "mid"]


def test_r3_later_registrations_follow():
    grp = Group("cli", commands=[Command("zeta"), Command("mid")])
    grp.add_command(Command("alpha"))
    assert _names(grp) == ["zeta", "mid", "alpha"]


def test_r4_help_listing_order():
    grp = _group("zeta", "alpha", "mid")
    grp.add_command(Command("beta", hidden=True))
    grp.add_command(Command("gamma"))
    assert _help_commands(grp) == ["zeta", "alpha", "mid", "gamma"]


def test_r5_completion_order():
    grp = _group("push", "pull", "init", "prune")
    grp.add_command(Command("purge", hidden=True))
    failures = []
    for incomplete, expected in [
        ("", ["push", "pull", "init", "prune"]),
        ("p", ["push", "pull", "prune"]),
        ("pu", ["push", "pull"]),
        ("x", []),
    ]:
        got = _complete(grp, [], incomplete)
        if got != expected:
            failures.append(f"{incomplete!r}: expected {expected}, got {got}")
    assert not failures, "; ".join(failures)


def test_r5_nested_group_completion_order():
    cli = Group("cli")
    remote = Group("remote")
    for name in ("rename", "add", "remove"):
        remote.add_command(Command(name))
    cli.add_command(remote)
    assert _complete(cli, ["remote"], "re") == ["rename", "remove"]
    assert _complete(cli, ["remote"], "") == ["rename", "add", "remove"]


def test_r6_default_false():
    assert Group("cli").sort_commands is False
    assert CommandCollection("cli").sort_commands is False


def test_r6_constructor_stores_value():
    assert Group("cli", sort_commands=True).sort_commands is True
    assert Group("cli", sort_commands=False).sort_commands is False
    assert CommandCollection("cli", sort_commands=True).sort_commands is True


def test_r6_decorators_pass_through():
    @click.group(sort_commands=True)
    def cli():
        pass

    @cli.group(sort_commands=True)
    def sub():
        pass

    assert cli.sort_commands is True
    assert sub.sort_commands is True


def test_r7_sorted_listing():
    grp = _group("beta", "alpha", "Zulu", "_x", "alpha2", "Alpha", sort_commands=True)
    assert _names(grp) == ["Alpha", "Zulu", "_x", "alpha", "alpha2", "beta"]


def test_r7_sorted_help():
    grp = _group("zeta", "alpha", "mid", sort_commands=True)
    assert _help_commands(grp) == ["alpha", "mid", "zeta"]


def test_r7_sorted_completion():
    grp = _group("push", "pull", "init", "prune", sort_commands=True)
    assert _complete(grp, [], "") == ["init", "prune", "pull", "push"]


def test_r8_attribute_change_after_registration():
    grp = _group("zeta", "alpha", "mid")
    assert _names(grp) == ["zeta", "alpha", "mid"]
    grp.sort_commands = True
    assert _names(grp) == ["alpha", "mid", "zeta"]
    grp.add_command(Command("beta"))
    assert _names(grp) == ["alpha", "beta", "mid", "zeta"]
    grp.sort_commands = False
    assert _names(grp) == ["zeta", "alpha", "mid", "beta"]


def test_r9_rejects_non_bool():
    failures = []
    for value, type_name in [
        (1, "int"),
        (0, "int"),
        (None, "NoneType"),
        ("yes", "str"),
        (1.0, "float"),
        ([], "list"),
    ]:
        expected = f"'sort_commands' must be a bool, not {type_name!r}."
        try:
            Group("cli", sort_commands=value)
        except TypeError as e:
            if str(e) != expected:
                failures.append(f"{value!r}: wrong message {str(e)!r}")
        else:
            failures.append(f"{value!r}: no TypeError")
    assert not failures, "; ".join(failures)


def test_r9_collection_rejects_non_bool():
    try:
        CommandCollection("cli", sort_commands="no")
    except TypeError as e:
        assert str(e) == "'sort_commands' must be a bool, not 'str'."
    else:
        raise AssertionError("no TypeError")


def test_r10_collection_order():
    a = _group("a2", "a1")
    b = _group("b2", "b1", sort_commands=True)
    c = _group("c9", "c1")
    coll = CommandCollection("cli", sources=[a, b])
    coll.add_command(Command("own2"))
    coll.add_command(Command("own1"))
    coll.add_source(c)
    assert _names(coll) == ["own2", "own1", "a2", "a1", "b1", "b2", "c9", "c1"]


def test_r10_collection_help_order():
    a = _group("zeta", "alpha")
    b = _group("mid")
    coll = CommandCollection("cli", sources=[b, a])
    assert _help_commands(coll) == ["mid", "zeta", "alpha"]


def test_r11_collection_dedup_first_occurrence():
    a = _group("k", "m")
    b = _group("b", "k")
    coll = CommandCollection("cli", sources=[a, b])
    coll.add_command(Command("m"))
    assert _names(coll) == ["m", "k", "b"]


def test_r11_collection_dedup_between_sources():
    a = _group("s", "q")
    b = _group("q", "c", "s", "d")
    coll = CommandCollection("cli", sources=[a, b])
    assert _names(coll) == ["s", "q", "c", "d"]


def test_r12_collection_sorted():
    a = _group("z", "a")
    b = _group("b", "a")
    coll = CommandCollection("cli", sources=[a, b], sort_commands=True)
    coll.add_command(Command("m"))
    assert _names(coll) == ["a", "b", "m", "z"]
