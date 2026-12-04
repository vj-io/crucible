"""jsoncpp's own prompts: same rules and placeholders as the shared ones,
C++ conventions instead of Python ones."""

from __future__ import annotations

import re

import pytest

from crucible.adapters import get_adapter
from crucible.agents import runner
from crucible.config import PROMPTS

A = get_adapter("jsoncpp")
OWN = sorted(p.stem for p in A.prompts_dir.glob("*.md"))
SHARED = sorted(p.stem for p in PROMPTS.glob("*.md"))
PLACEHOLDER = re.compile(r"\{(\w+)\}")
PYTHON_WORDS = re.compile(r"pytest|conftest|parametri[sz]e|\bimport", re.I)


def test_the_agent_prompts_have_jsoncpp_copies():
    assert {"setter", "solver", "breaker", "ablator", "repair"} <= set(OWN)
    assert set(OWN) <= set(SHARED)  # an override, never a prompt of its own


@pytest.mark.parametrize("name", OWN)
def test_own_prompt_keeps_every_placeholder_and_renders(name):
    shared = set(PLACEHOLDER.findall((PROMPTS / f"{name}.md").read_text()))
    own_text = (A.prompts_dir / f"{name}.md").read_text()
    assert set(PLACEHOLDER.findall(own_text)) == shared
    assert runner.prompt_text(name, A.prompts_dir) == own_text  # the copy is used
    values = {k: f"<value of {k}>" for k in shared}
    text = runner.render(name, values, A.prompts_dir)
    assert not PLACEHOLDER.search(text)
    assert all(v in text for v in values.values())
    if shared:  # the check above can fail: unrendered, the placeholders remain
        assert PLACEHOLDER.search(runner.render(name, {}, A.prompts_dir))


@pytest.mark.parametrize("name", SHARED)
def test_no_prompt_jsoncpp_agents_get_speaks_python(name):
    """Every prompt as a jsoncpp agent receives it: its own copy, or the
    shared one where no copy was needed."""
    text = runner.prompt_text(name, A.prompts_dir)
    assert not PYTHON_WORDS.search(text), PYTHON_WORDS.search(text)


def test_the_python_word_check_fires_on_the_shared_prompts():
    for name in ("setter", "breaker", "ablator", "workdir_rules"):
        assert PYTHON_WORDS.search(runner.prompt_text(name)), name


def test_workdir_rules_name_the_save_helpers_only_when_asked():
    assert "./crucible-save" in runner.workdir_rules(True, A.prompts_dir)
    assert "./crucible-save" not in runner.workdir_rules(False, A.prompts_dir)
