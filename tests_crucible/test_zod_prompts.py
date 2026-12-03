"""zod's own prompts (prompts/zod/): the shared prompts with click's language
and runner wording replaced, every placeholder, heading and table row kept."""

from __future__ import annotations

import re

import pytest

from crucible.adapters import get_adapter
from crucible.agents import runner

ZOD = get_adapter("zod")
SHARED = runner.PROMPTS
OWN = sorted(p.stem for p in ZOD.prompts_dir.glob("*.md"))
PLACEHOLDER = re.compile(r"\{(\w+)\}")
CLICK_WORDS = re.compile(
    r"pytest|conftest|parametri[sz]e|python|standard library", re.I
)


def test_the_agents_that_edit_code_have_zod_prompts():
    assert ZOD.prompts_dir == SHARED / "zod"
    assert {"setter", "solver", "breaker", "ablator", "repair", "workdir_rules"} <= set(
        OWN
    )
    for name in ("judge", "instruction_style"):  # language-neutral: shared
        assert not CLICK_WORDS.search((SHARED / f"{name}.md").read_text()), name


@pytest.mark.parametrize("name", OWN)
def test_same_placeholders_and_structure_as_the_shared_prompt(name):
    own = (ZOD.prompts_dir / f"{name}.md").read_text()
    shared = (SHARED / f"{name}.md").read_text()
    assert set(PLACEHOLDER.findall(own)) == set(PLACEHOLDER.findall(shared))
    pick = lambda t, p: [ln for ln in t.splitlines() if ln.startswith(p)]  # noqa: E731
    assert pick(own, "#") == pick(shared, "#")  # every section, in order
    assert pick(own, "|") == pick(shared, "|")  # every table row (repair's rules)
    assert len(own.splitlines()) >= len(shared.splitlines())  # nothing cut


@pytest.mark.parametrize("name", OWN)
def test_renders_with_no_placeholder_left_and_no_click_wording(name):
    shared = (SHARED / f"{name}.md").read_text()
    values = {k: f"<{k}>" for k in PLACEHOLDER.findall(shared)}
    text = runner.render(name, values, ZOD.prompts_dir)
    assert text != runner.render(name, values)  # the zod copy, not the shared one
    assert not PLACEHOLDER.search(text), PLACEHOLDER.findall(text)
    assert not CLICK_WORDS.search(text), CLICK_WORDS.findall(text)


def test_workdir_rules_render_through_the_adapter():
    text = runner.workdir_rules(True, ZOD.prompts_dir)
    assert "pinned image" in text and "./crucible-save" in text
    assert "{" not in text


def test_click_prompts_unchanged():
    click = get_adapter("click")
    assert not click.prompts_dir.exists()
    for name in OWN:
        assert (
            runner.prompt_text(name, click.prompts_dir)
            == (SHARED / f"{name}.md").read_text()
        )


def test_task_toml_template_differs_only_in_the_artifacts_comment():
    own = (ZOD.templates_dir / "task.toml.j2").read_text()
    shared = (runner.ROOT / "templates" / "task.toml.j2").read_text()
    code = lambda t: [ln for ln in t.splitlines() if not ln.startswith("#")]  # noqa: E731
    assert code(own) == code(shared)
    assert not re.search(r"conftest|pyproject", own) and "packages/zod/src" in own
