from collections import abc
from collections import deque
from collections import UserList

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


def test_r1_hidden_commands_listed():
    grp = _group("zeta", "alpha")
    grp.add_command(Command("beta", hidden=True))
    grp.add_command(Command("gamma"))
    assert _names(grp) == ["zeta", "alpha", "beta", "gamma"]


def test_r1_chain_group_order():
    grp = _group("zeta", "alpha", "mid", chain=True)
    assert _names(grp) == ["zeta", "alpha", "mid"]


def test_r1_listing_reflects_commands_dict():
    grp = _group("zeta", "alpha", "mid")
    grp.commands["beta"] = Command("beta")
    del grp.commands["alpha"]
    assert _names(grp) == ["zeta", "mid", "beta"]


def test_r1_listing_reflects_changes_with_same_context():
    grp = _group("zeta", "alpha")
    ctx = Context(grp)
    assert grp.list_commands(ctx) == ["zeta", "alpha"]
    grp.add_command(Command("mid"))
    grp.commands["beta"] = Command("beta")
    del grp.commands["zeta"]
    assert grp.list_commands(ctx) == ["alpha", "mid", "beta"]


def test_r2_reregistration_keeps_position():
    grp = _group("push", "init", "clone")
    replacement = Command("init", help="new")
    grp.add_command(replacement)
    assert _names(grp) == ["push", "init", "clone"]
    assert grp.commands["init"] is replacement


def test_r2_reregistration_under_explicit_name():
    grp = _group("push", "init", "clone")
    other = Command("other")
    grp.add_command(other, name="push")
    assert _names(grp) == ["push", "init", "clone"]
    assert grp.commands["push"] is other


def test_r2_constructor_duplicate_name_later_wins():
    first = Command("zeta", help="first")
    second = Command("zeta", help="second")
    grp = Group("cli", commands=[first, Command("alpha"), second])
    assert _names(grp) == ["zeta", "alpha"]
    assert grp.commands["zeta"] is second


def test_r3_sequence_order():
    grp = Group(
        "cli", commands=[Command("zeta"), Command("alpha"), Command("mid")]
    )
    assert _names(grp) == ["zeta", "alpha", "mid"]


def test_r3_tuple_order():
    grp = Group(
        "cli", commands=(Command("zeta"), Command("alpha"), Command("mid"))
    )
    assert _names(grp) == ["zeta", "alpha", "mid"]


def test_r3_other_sequence_order():
    grp = Group(
        "cli",
        commands=UserList([Command("zeta"), Command("alpha"), Command("mid")]),
    )
    assert _names(grp) == ["zeta", "alpha", "mid"]


def test_r3_any_abc_sequence_order():
    class Commands(abc.Sequence):
        def __init__(self, items):
            self._items = items

        def __getitem__(self, index):
            return self._items[index]

        def __len__(self):
            return len(self._items)

    items = [Command("zeta"), Command("alpha"), Command("mid")]
    assert _names(Group("cli", commands=Commands(items))) == ["zeta", "alpha", "mid"]
    assert _names(Group("cli", commands=deque(items))) == ["zeta", "alpha", "mid"]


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


def test_r4_help_lists_additional_names():
    grp = _group("status", "add")
    grp.add_command(grp.commands["status"], name="st")
    assert _help_commands(grp) == ["status", "add", "st"]


def test_r4_help_omits_hidden_additional_name():
    grp = _group("zeta", "alpha")
    secret = Command("secret", hidden=True)
    grp.add_command(secret)
    grp.add_command(secret, name="sec")
    grp.add_command(Command("mid"))
    assert _help_commands(grp) == ["zeta", "alpha", "mid"]


def test_r4_sorted_collection_help_lists_sources():
    a = _group("zeta", "alpha")
    b = _group("mid")
    coll = CommandCollection("cli", sources=[a, b], sort_commands=True)
    coll.add_command(Command("own"))
    assert _help_commands(coll) == ["alpha", "mid", "own", "zeta"]


def test_r4_collection_help_omits_hidden_source_commands():
    for sort, expected in [
        (False, ["own", "zeta", "alpha"]),
        (True, ["alpha", "own", "zeta"]),
    ]:
        a = _group("zeta")
        a.add_command(Command("hid", hidden=True))
        a.add_command(Command("alpha"))
        coll = CommandCollection("cli", sources=[a], sort_commands=sort)
        coll.add_command(Command("own"))
        assert _help_commands(coll) == expected, sort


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


def test_r5_completion_prefix_is_case_sensitive():
    grp = _group("pull", "Push", "push", "prune")
    assert _complete(grp, [], "p") == ["pull", "push", "prune"]
    assert _complete(grp, [], "P") == ["Push"]


def test_r5_completion_matches_prefix_only():
    grp = _group("push", "init", "repush", "pull")
    assert _complete(grp, [], "pu") == ["push", "pull"]


def test_r5_completion_lists_additional_names():
    grp = _group("status", "add")
    grp.add_command(grp.commands["status"], name="st")
    assert _complete(grp, [], "") == ["status", "add", "st"]
    assert _complete(grp, [], "s") == ["status", "st"]


def test_r5_collection_completion_order():
    a = _group("push", "init")
    b = _group("pull")
    coll = CommandCollection("cli", sources=[a, b])
    assert _complete(coll, [], "") == ["push", "init", "pull"]
    assert _complete(coll, [], "pu") == ["push", "pull"]


def test_r5_collection_completion_omits_hidden_source_commands():
    a = _group("push")
    a.add_command(Command("purge", hidden=True))
    a.add_command(Command("pull"))
    coll = CommandCollection("cli", sources=[a])
    assert _complete(coll, [], "p") == ["push", "pull"]


def test_r5_chain_sibling_completion_order():
    grp = _group("zeta", "mid", "alpha", "beta", chain=True)
    assert _complete(grp, ["mid"], "") == ["zeta", "alpha", "beta"]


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


def test_r6_subgroup_default_not_inherited():
    @click.group(sort_commands=True)
    def cli():
        pass

    @cli.group()
    def sub():
        pass

    assert sub.sort_commands is False


def test_r6_same_class_subgroup_default_not_inherited():
    cli = Group("cli", sort_commands=True)
    cli.group_class = type

    @cli.group()
    def sub():
        pass

    assert type(sub) is Group
    assert sub.sort_commands is False


def test_r6_custom_group_class_default_not_inherited():
    class Custom(Group):
        pass

    cli = Group("cli", sort_commands=True)
    cli.group_class = Custom

    @cli.group()
    def sub():
        pass

    assert type(sub) is Custom
    assert sub.sort_commands is False


def test_r6_group_class_passes_explicit_value():
    class Custom(Group):
        pass

    for group_class, cls in [(type, Group), (Custom, Custom)]:
        cli = Group("cli")
        cli.group_class = group_class

        @cli.group(sort_commands=True)
        def sub():
            pass

        assert type(sub) is cls
        assert sub.sort_commands is True, group_class


def test_r7_sorted_listing():
    grp = _group("beta", "alpha", "Zulu", "_x", "alpha2", "Alpha", sort_commands=True)
    assert _names(grp) == ["Alpha", "Zulu", "_x", "alpha", "alpha2", "beta"]


def test_r7_sorted_listing_digits_by_code_point():
    grp = _group("cmd2", "cmd10", "cmd1", sort_commands=True)
    assert _names(grp) == ["cmd1", "cmd10", "cmd2"]


def test_r7_sorted_listing_dash_by_code_point():
    grp = _group("a_b", "ab", "aB", "a-b", sort_commands=True)
    assert _names(grp) == ["a-b", "aB", "a_b", "ab"]


def test_r7_sorted_listing_accented_by_code_point():
    grp = _group("é", "f", "e", sort_commands=True)
    assert _names(grp) == ["e", "f", "é"]


def test_r7_sorted_listing_includes_hidden():
    grp = _group("zeta", "alpha", sort_commands=True)
    grp.add_command(Command("beta", hidden=True))
    assert _names(grp) == ["alpha", "beta", "zeta"]


def test_r7_sorted_by_registered_name():
    grp = _group("zeta", "mid", sort_commands=True)
    grp.add_command(grp.commands["zeta"], name="alias")
    assert _names(grp) == ["alias", "mid", "zeta"]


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


def test_r8_attribute_change_same_context():
    grp = _group("zeta", "alpha", "mid")
    ctx = Context(grp)
    assert grp.list_commands(ctx) == ["zeta", "alpha", "mid"]
    grp.sort_commands = True
    assert grp.list_commands(ctx) == ["alpha", "mid", "zeta"]
    grp.sort_commands = False
    assert grp.list_commands(ctx) == ["zeta", "alpha", "mid"]


def test_r8_collection_attribute_change():
    a = _group("zeta", "alpha")
    b = _group("mid")
    coll = CommandCollection("cli", sources=[a, b])
    assert _names(coll) == ["zeta", "alpha", "mid"]
    coll.sort_commands = True
    assert _names(coll) == ["alpha", "mid", "zeta"]
    coll.sort_commands = False
    assert _names(coll) == ["zeta", "alpha", "mid"]

    coll = CommandCollection("cli", sources=[a, b], sort_commands=True)
    assert _names(coll) == ["alpha", "mid", "zeta"]
    coll.sort_commands = False
    assert _names(coll) == ["zeta", "alpha", "mid"]


def test_r8_collection_attribute_change_same_context():
    coll = CommandCollection("cli", sources=[_group("zeta", "alpha"), _group("mid")])
    ctx = Context(coll)
    assert coll.list_commands(ctx) == ["zeta", "alpha", "mid"]
    coll.sort_commands = True
    assert coll.list_commands(ctx) == ["alpha", "mid", "zeta"]
    coll.sort_commands = False
    assert coll.list_commands(ctx) == ["zeta", "alpha", "mid"]


_NON_BOOLS = [
    (1, "int"),
    (0, "int"),
    (None, "NoneType"),
    ("yes", "str"),
    ("true", "str"),
    ("False", "str"),
    ("1", "str"),
    ("0", "str"),
    (1.0, "float"),
    ([], "list"),
]


def _check_rejects(cls, cases):
    failures = []
    for value, type_name in cases:
        expected = f"'sort_commands' must be a bool, not {type_name!r}."
        try:
            cls("cli", sort_commands=value)
        except TypeError as e:
            if str(e) != expected:
                failures.append(f"{value!r}: wrong message {str(e)!r}")
        else:
            failures.append(f"{value!r}: no TypeError")
    assert not failures, "; ".join(failures)


def test_r9_rejects_non_bool():
    _check_rejects(Group, _NON_BOOLS)


def test_r9_collection_rejects_non_bool():
    _check_rejects(CommandCollection, _NON_BOOLS)


def test_r9_message_uses_type_name():
    class Flag:
        pass

    _check_rejects(Group, [(Flag(), "Flag")])
    _check_rejects(CommandCollection, [(Flag(), "Flag")])


def test_r9_message_uses_actual_type_not_reported_class():
    class Proxy:
        @property
        def __class__(self):
            return int

    _check_rejects(Group, [(Proxy(), "Proxy")])
    _check_rejects(CommandCollection, [(Proxy(), "Proxy")])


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


def test_r10_source_list_commands_used():
    class Reversed(Group):
        def list_commands(self, ctx):
            return list(reversed(self.commands))

    rev = Reversed("rev")
    for name in ("r1", "r2", "r3"):
        rev.add_command(Command(name))
    coll = CommandCollection("cli", sources=[rev])
    assert _names(coll) == ["r3", "r2", "r1"]

    inner = CommandCollection("inner", sources=[_group("x2", "x1")])
    outer = CommandCollection("cli", sources=[inner, _group("y")])
    assert _names(outer) == ["x2", "x1", "y"]


def test_r10_source_hidden_names_listed():
    a = _group("zeta")
    a.add_command(Command("hid", hidden=True))
    a.add_command(Command("alpha"))
    coll = CommandCollection("cli", sources=[a])
    assert _names(coll) == ["zeta", "hid", "alpha"]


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


def test_r11_collection_dedup_is_case_sensitive():
    a = _group("build", "x")
    b = _group("Build", "x")
    coll = CommandCollection("cli", sources=[a, b])
    assert _names(coll) == ["build", "x", "Build"]


def test_r11_collection_dedup_dash_underscore_distinct():
    a = _group("foo-bar", "x")
    b = _group("foo_bar", "x")
    coll = CommandCollection("cli", sources=[a, b])
    assert _names(coll) == ["foo-bar", "x", "foo_bar"]


def test_r11_collection_dedup_unicode_forms_distinct():
    composed = "café"
    decomposed = "café"
    a = _group(composed, "x")
    b = _group(decomposed, "x")
    coll = CommandCollection("cli", sources=[a, b])
    assert _names(coll) == [composed, "x", decomposed]


def test_r11_collection_dedup_by_name_not_command():
    shared = Command("x")
    a = _group("zeta")
    a.add_command(shared)
    a.add_command(shared, name="x2")
    b = Group("b")
    b.add_command(shared, name="y")
    coll = CommandCollection("cli", sources=[a, b])
    assert _names(coll) == ["zeta", "x", "x2", "y"]


def test_r12_collection_sorted():
    a = _group("z", "a")
    b = _group("b", "a")
    coll = CommandCollection("cli", sources=[a, b], sort_commands=True)
    coll.add_command(Command("m"))
    assert _names(coll) == ["a", "b", "m", "z"]


def test_r12_collection_sorted_by_code_point():
    a = _group("beta", "Alpha")
    b = _group("_x", "Zulu", "alpha")
    coll = CommandCollection("cli", sources=[a, b], sort_commands=True)
    assert _names(coll) == ["Alpha", "Zulu", "_x", "alpha", "beta"]


def test_r12_collection_sorted_includes_hidden():
    a = _group("zeta")
    a.add_command(Command("hid", hidden=True))
    coll = CommandCollection("cli", sources=[a], sort_commands=True)
    coll.add_command(Command("secret", hidden=True))
    coll.add_command(Command("alpha"))
    assert _names(coll) == ["alpha", "hid", "secret", "zeta"]


def test_r12_collection_without_sources_sorted():
    coll = CommandCollection("cli", sort_commands=True)
    for name in ("zeta", "alpha", "mid"):
        coll.add_command(Command(name))
    assert _names(coll) == ["alpha", "mid", "zeta"]
