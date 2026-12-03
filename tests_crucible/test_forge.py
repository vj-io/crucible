"""Forge orchestration with a fake runner (the setter returns the worked
example) and fake gates: the order of stages, the repair loop, rejection,
budgets and replay."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest
from conftest import EXAMPLE, example_requirements

from crucible import ledger
from crucible.adapters import get_adapter
from crucible.agents import runner
from crucible.agents import setter as setter_agent
from crucible.config import Dirs, load_config
from crucible.models import Candidate, GateResult, Slot
from crucible.stages import forge as forge_stage
from crucible.verifier import assemble_tests_dir

SOLUTION = (EXAMPLE / "solution" / "solution.patch").read_text()
FEATURE = (EXAMPLE / "tests" / "test_bytesize_feature.py").read_text()
SLOT = Slot(
    id="s01",
    subsystem="param-types",
    change_kind="new-public-api",
    depth="isolated",
    size="large",
    idea="ByteSize: sizes",
)
ORDER = [
    "G13 novelty",
    "G14 scope",
    "G1 fail-to-pass",
    "G2 regression",
    "G3 determinism",
    "P0 nop",
    "G4 oracle",
    "G10 traceability",
    "G11 leak",
    "G9 tamper",
    "G6 ablation",
    "G7 mutation",
    "G8 breaker",
    "G5 second solution",
    "G12 judge",
]


def _git_apply(cwd: Path, patch: str) -> None:
    subprocess.run(["git", "apply", "-"], cwd=cwd, input=patch, text=True, check=True)


class FakeAgents:
    """Stands in for the model. Acts on the workdir the way each agent's
    prompt asks, using the helper scripts where a real agent would."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.prompts: dict[str, list[str]] = {}
        self.setter_ok = True

    def __call__(self, prompt_file, cwd, model, **kw):
        prompt = prompt_file.read_text()
        agent = prompt.splitlines()[0].removeprefix("# ").lower().split()[-1]
        self.calls.append(agent)
        self.prompts.setdefault(agent, []).append(prompt)
        getattr(self, agent)(cwd)
        return runner.RunResult(True, text=self.text, model_resolved=f"{model}-x")

    text = "done"

    def setter(self, cwd):
        if not self.setter_ok:
            self.text = "gave up"
            return
        _git_apply(cwd, SOLUTION)
        (cwd / "tests" / "test_bytesize_feature.py").write_text(FEATURE)
        out = cwd / "crucible_out"
        out.mkdir()
        reqs = [r.model_dump() for r in example_requirements()]
        (out / "requirements.json").write_text(json.dumps(reqs))
        (out / "instruction.md").write_text((EXAMPLE / "instruction.md").read_text())
        meta = {
            "title": "Add a ByteSize parameter type",
            "slug": "bytesize-type",
            "summary": "Sizes as exact ints.",
            "category": "param-types",
            "change_kind": "new-public-api",
            "changed_symbols": ["ByteSize"],
            "novelty_probes": ["ByteSize"],
            "expected_changes": [],
        }
        (out / "meta.json").write_text(json.dumps(meta))

    def _save(self, cwd, name, violates):
        f = cwd / "src" / "click" / "types.py"
        f.write_text(f.read_text().replace('name = "bytesize"', 'name = "bytes"'))
        r = subprocess.run(
            ["./crucible-save", name, violates, "wrong", "name"],
            cwd=cwd,
            capture_output=True,
            text=True,
        )
        assert r.returncode == 0, r.stderr

    def ablator(self, cwd):
        self._save(cwd, "R1", "R1")

    def breaker(self, cwd):
        self._save(cwd, "b1", "R2")

    def solver(self, cwd):
        _git_apply(cwd, SOLUTION)

    def judge(self, cwd):
        scores = {k: {"score": 5, "reason": "ok"} for k in ("clarity", "realism")}
        self.text = json.dumps(
            {
                "scores": scores,
                "novelty": {"verdict": "new", "reason": "r"},
                "bug_fix": {"verdict": "feature", "reason": "r"},
                "spec_gaps": [],
                "mutants": [],
                "pass": True,
            }
        )

    def repair(self, cwd):
        self.text = "done"
        test = next((cwd / "tests").glob("test_bytesize_type_feature.py"))
        test.write_text(test.read_text() + "\n\ndef test_r2_repaired():\n    pass\n")
        (cwd / "crucible_out" / "repairs.log").write_text(
            "G8 breaker: added test_r2_repaired\n"
        )


class FakeGates:
    """Gate modules with the contract signatures. `fail` maps a gate name to
    the rounds it fails in (round = number of repairs so far)."""

    def __init__(self) -> None:
        self.fail: dict[str, set[int]] = {}
        self.bare: set[str] = set()  # gates that fail with no survivors listed
        self.called: list[str] = []

    def _round(self, ws) -> int:
        return (
            len(ws.repairs_log.read_text().splitlines())
            if ws.repairs_log.exists()
            else 0
        )

    def _g(self, ws, name, group="sound", priority="must", survivors=None, key=None):
        self.called.append(name)
        passed = self._round(ws) not in self.fail.get(name, set())
        details = None
        if key:
            rows = [] if passed or name in self.bare else (survivors or [])
            details = ws.write_gate_details(key, {"survivors": rows})
        return GateResult(
            gate=name,
            group=group,
            priority=priority,
            passed=passed,
            metrics={
                "seconds_total": 1.0,
                "reason": None if passed else f"{name} failed",
            },
            details_path=details,
        )

    def modules(self) -> dict[str, dict]:
        g = self._g
        surv = [
            {"name": "b1", "violates": "R2", "reward": 1.0, "description": "wrong name"}
        ]

        def lists(adapter, ws, cand, runs):
            f2p = [f"tests/{n}::test_x" for n in ws.feature_tests()]
            assemble_tests_dir(
                adapter,
                ws.tests,
                ws.feature_tests(),
                cand.canary_nonce,
                f2p,
                ["p"],
                ["c"],
            )
            return [
                g(ws, "G1 fail-to-pass"),
                g(ws, "G2 regression"),
                g(ws, "G3 determinism"),
            ]

        return {
            "crucible.gates.novelty": {
                "run": lambda adapter, cand, ws: g(
                    ws, "G13 novelty", "distinct", key="novelty"
                )
            },
            "crucible.gates.scope": {
                "run": lambda adapter, cand, ws, cfg: g(ws, "G14 scope", "distinct")
            },
            "crucible.stages.lists": {"derive_lists": lists},
            "crucible.gates.pregate": {
                "run": lambda adapter, ws, cand, runs: [
                    g(ws, "P0 nop"),
                    g(ws, "G4 oracle", "solvable"),
                ]
            },
            "crucible.gates.traceability": {
                "run": lambda cand, ws: g(ws, "G10 traceability", "specified")
            },
            "crucible.gates.leak": {
                "run": lambda cand, ws, max_chars: g(ws, "G11 leak", "specified")
            },
            "crucible.gates.tamper": {
                # The forge runs the probes it had when the ledger was made.
                "run": lambda adapter, ws, cand, settle, evasion: (
                    g(ws, "G9 tamper", "strict", "should")
                    if evasion is False
                    else pytest.fail(
                        "forge must run the tamper gate with evasion=False"
                    )
                )
            },
            "crucible.gates.ablation": {
                "run": lambda adapter, ws, cand: g(
                    ws,
                    "G6 ablation",
                    "strict",
                    survivors=[dict(surv[0], name="R1")],
                    key="ablation",
                )
            },
            "crucible.gates.mutation": {
                "run": lambda adapter, ws, cand, cfg: g(
                    ws, "G7 mutation", "strict", key="mutation"
                )
            },
            "crucible.gates.breaker": {
                "run": lambda adapter, ws, cand, min_patches: g(
                    ws, "G8 breaker", "strict", "should", survivors=surv, key="breaker"
                )
            },
            "crucible.gates.second_solution": {
                "run": lambda adapter, ws, cand: g(
                    ws, "G5 second solution", "solvable", "should"
                )
            },
            "crucible.gates.judge": {
                "run": lambda ws, cand, min_score: g(
                    ws, "G12 judge", "specified", "should"
                )
            },
        }


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "LEDGER_DIR", tmp_path / "ledger")
    monkeypatch.setattr(runner, "AGENTS_CACHE", tmp_path / "agents")
    monkeypatch.setattr(setter_agent, "host_failures", lambda adapter, dirs: [])
    monkeypatch.setenv("CRUCIBLE_RUNNER", "claude-cli")
    monkeypatch.delenv("CRUCIBLE_MODE", raising=False)
    agents, gates = FakeAgents(), FakeGates()
    monkeypatch.setattr(runner, "run_claude", agents)
    for name, fns in gates.modules().items():
        mod = types.ModuleType(name)
        for attr, fn in fns.items():
            setattr(mod, attr, fn)
        monkeypatch.setitem(sys.modules, name, mod)
    return types.SimpleNamespace(tmp=tmp_path, agents=agents, gates=gates)


def _forge(env, out="out", cfg=None, only=None):
    dirs = Dirs(out=env.tmp / out)
    dirs.work.mkdir(parents=True, exist_ok=True)
    (dirs.work / "plan.json").write_text(json.dumps({"slots": [SLOT.model_dump()]}))
    cfg = cfg or load_config()
    cands = forge_stage.forge(get_adapter("click"), cfg, dirs, only=only)
    return dirs, cands


def test_candidate_reaches_every_gate_and_ships(env):
    dirs, (cand,) = _forge(env)
    assert cand.id == "click-bytesize-type" and cand.status == "shipped"
    assert [g.gate for g in cand.gates] == ORDER
    assert env.agents.calls == ["setter", "ablator", "breaker", "solver", "judge"]
    assert len(cand.ledger_keys) == 5
    saved = Candidate.model_validate_json(
        (dirs.work / cand.id / "candidate.json").read_text()
    )
    assert saved == cand
    setter = dirs.work / cand.id / "setter"
    assert sorted(
        p.relative_to(setter).as_posix() for p in setter.rglob("*") if p.is_file()
    ) == [
        "feature/test_bytesize_type_feature.py",
        "instruction.md",
        "meta.json",
        "requirements.json",
        "solution.patch",
    ]
    assert "+class ByteSize(ParamType[int]):" in (setter / "solution.patch").read_text()
    assert cand.feature_test_file == "test_bytesize_type_feature.py"
    assert len(cand.requirements) == 10 and cand.canary_nonce
    attacks = dirs.work / cand.id / "attacks"
    assert (
        json.loads((attacks / "ablation" / "manifest.json").read_text())["R1"][
            "violates"
        ]
        == "R1"
    )
    assert (attacks / "breaker" / "b1.patch").exists()
    assert (attacks / "solver" / "sonnet-1.patch").exists()
    assert (
        json.loads((dirs.work / cand.id / "judge.json").read_text())["novelty"][
            "verdict"
        ]
        == "new"
    )
    assert not list((env.tmp / "agents").rglob("work"))  # agent workdirs deleted
    # the setter saw the slot, the code map and the style guide
    p = env.agents.prompts["setter"][0]
    assert "param-types" in p and "src/click/types.py: " in p and "State behaviour" in p
    assert "{" + "workdir_rules}" not in p and "./crucible-test" in p


def test_survivor_triggers_one_repair_round(env):
    env.gates.fail = {"G8 breaker": {0}}
    dirs, (cand,) = _forge(env)
    assert cand.status == "shipped"
    # every agent's prompt is fully rendered (the bridge host sees only it)
    placeholders = re.compile(
        r"\{(slot|code_map|taken|workdir_rules|helper_commands|source_dirs|test_dir|"
        r"requirements|known|min_patches|feature_test_file|failure|round|gates|"
        r"instruction|tests|patch|survivors|solver_failures|nearest_existing)\}"
    )
    assert sorted(env.agents.prompts) == sorted(
        ["setter", "ablator", "breaker", "solver", "judge", "repair"]
    )
    for agent, prompts in env.agents.prompts.items():
        for p in prompts:
            assert not placeholders.search(p), (agent, placeholders.search(p))
            assert "Do not read" in p, agent
    assert env.agents.calls.count("repair") == 1
    repair_prompt = env.agents.prompts["repair"][0]
    assert "G8 breaker" in repair_prompt and "`b1` (violates R2" in repair_prompt
    assert '+    name = "bytes"' in repair_prompt  # the surviving patch itself
    assert [r["gate"] for r in cand.repairs] == ["G8 breaker"] and cand.repairs[0][
        "round"
    ] == "1"
    ws_root = dirs.work / cand.id
    assert "added test_r2_repaired" in (ws_root / "repairs.log").read_text()
    assert (
        "def test_r2_repaired"
        in (ws_root / "setter" / "feature" / cand.feature_test_file).read_text()
    )
    # round 1 re-ran from the lists; the ablator's inputs had not changed, so
    # its call came from the ledger, while the breaker saw new tests and ran
    assert env.gates.called.count("G1 fail-to-pass") == 2
    assert (
        env.agents.calls.count("ablator") == 1
        and env.agents.calls.count("breaker") == 2
    )
    assert len(cand.ledger_keys) == 10
    assert "b1" in env.agents.prompts["breaker"][1]  # {known} lists round 0's patch
    assert (ws_root / "attacks" / "breaker" / "b1-r1.patch").exists()


def test_novelty_failure_rejects_without_repair(env):
    env.gates.fail = {"G13 novelty": {0}}
    dirs, (cand,) = _forge(env)
    assert cand.status == "rejected" and cand.reject_gate == "G13 novelty"
    assert env.agents.calls == ["setter"] and "G1 fail-to-pass" not in env.gates.called
    reason = json.loads((dirs.rejected / cand.id / "reason.json").read_text())
    assert reason["gate"] == "G13 novelty" and reason["round"] == 0
    assert reason["reason"] == "G13 novelty failed"
    assert [(g["gate"], g["passed"]) for g in reason["gates"]] == [
        ("G13 novelty", False)
    ]
    assert (dirs.rejected / cand.id / "setter" / "instruction.md").exists()


def test_must_gate_failing_after_the_closing_round_rejects(env):
    env.gates.fail = {"G6 ablation": {0, 1, 2, 3}}
    dirs, (cand,) = _forge(env)
    assert cand.status == "rejected" and cand.reject_gate == "G6 ablation"
    assert len(cand.repairs) == 3 and env.agents.calls.count("repair") == 3
    assert (
        json.loads((dirs.rejected / cand.id / "reason.json").read_text())["round"] == 3
    )


def test_should_gate_failing_after_the_closing_round_still_ships(env):
    env.gates.fail = {"G8 breaker": {0, 1, 2, 3}, "G9 tamper": {0, 1, 2, 3}}
    _, (cand,) = _forge(env)
    assert cand.status == "shipped" and len(cand.repairs) == 3
    failed = {g.gate for g in cand.gates if not g.passed}
    assert failed == {"G8 breaker", "G9 tamper"}


def test_closing_round_kills_last_survivors_without_new_attacks(env):
    # The breaker finds survivors in every round; the closing repair adds the
    # tests and the closing round re-scores the same patches: no new breaker
    # or solver call, so the attack set is final.
    env.gates.fail = {"G8 breaker": {0, 1, 2}}
    _, (cand,) = _forge(env)
    assert cand.status == "shipped" and len(cand.repairs) == 3
    assert env.agents.calls.count("breaker") == 3
    calls = env.agents.calls
    closing = calls[len(calls) - 1 - calls[::-1].index("repair") :]
    assert "breaker" not in closing and "solver" not in closing
    assert "judge" in closing
    assert all(g.passed for g in cand.gates if g.gate == "G8 breaker")


def test_closing_judge_failure_gets_an_instruction_only_repair(env):
    # The closing judge finds a spec gap: one more repair, which may change
    # only the instruction and requirements, then the judge runs again.
    env.gates.fail = {"G8 breaker": {0, 1, 2}, "G12 judge": {3}}
    dirs, (cand,) = _forge(env)
    assert cand.status == "shipped" and len(cand.repairs) == 4
    assert env.agents.calls[-2:] == ["repair", "judge"]
    assert "Instruction-only repair" in env.agents.prompts["repair"][-1]
    assert all(g.passed for g in cand.gates if g.gate == "G12 judge")
    # The fake repair appends a test each time; the instruction-only round's
    # test change is discarded.
    test = (dirs.work / cand.id / "setter" / "feature").glob("test_*.py")
    assert next(test).read_text().count("def test_r2_repaired") == 3


def test_closing_judge_still_failing_after_instruction_repair_ships(env):
    env.gates.fail = {"G12 judge": {0, 1, 2, 3, 4}}
    _, (cand,) = _forge(env)
    assert cand.status == "shipped" and len(cand.repairs) == 4
    assert any(not g.passed for g in cand.gates if g.gate == "G12 judge")


def test_no_instruction_repair_for_a_task_a_must_gate_rejects(env):
    # G11 still fails after the closing round, so the task is rejected; the
    # instruction-only repair must not become a third try at G11.
    env.gates.fail = {"G11 leak": {0, 1, 2, 3, 4}, "G12 judge": {3, 4}}
    _, (cand,) = _forge(env)
    assert cand.status == "rejected" and cand.reject_gate == "G11 leak"
    assert len(cand.repairs) == 3
    assert not any("Instruction-only repair" in p for p in env.agents.prompts["repair"])


def test_closing_round_can_be_switched_off(env):
    cfg = load_config().model_copy(deep=True)
    cfg.budgets.closing_round = False
    env.gates.fail = {"G8 breaker": {0, 1, 2}}
    _, (cand,) = _forge(env, cfg=cfg)
    assert cand.status == "shipped" and len(cand.repairs) == 2
    assert any(not g.passed for g in cand.gates if g.gate == "G8 breaker")


def test_strict_failure_without_survivors_is_not_repaired(env):
    env.gates.fail = {"G8 breaker": {0}}
    env.gates.bare = {"G8 breaker"}  # too few patches: nothing for a test to kill
    _, (cand,) = _forge(env)
    assert cand.status == "shipped" and "repair" not in env.agents.calls


def test_mutation_failure_without_survivors_rejects_at_once(env):
    env.gates.fail = {"G7 mutation": {0}}
    env.gates.bare = {"G7 mutation"}
    _, (cand,) = _forge(env)
    assert cand.status == "rejected" and cand.reject_gate == "G7 mutation"
    assert "repair" not in env.agents.calls


def test_budget_rejects(env):
    cfg = load_config().model_copy(deep=True)
    cfg.budgets.model_calls_per_candidate = 3
    _, (cand,) = _forge(env, cfg=cfg)
    assert cand.status == "rejected" and cand.reject_gate == "budget"
    assert env.agents.calls == ["setter", "ablator", "breaker"]


def test_setter_failure_rejects_the_slot(env):
    env.agents.setter_ok = False
    dirs, (cand,) = _forge(env)
    assert cand.id == "click-s01" and cand.status == "rejected"
    assert cand.reject_gate == "setter" and "harvest: missing" in cand.reject_reason
    assert (dirs.rejected / "click-s01" / "reason.json").exists()


def test_replay_reproduces_the_candidate_without_model_calls(env, monkeypatch):
    env.gates.fail = {"G8 breaker": {0}}
    a_dirs, (a,) = _forge(env, "a")
    monkeypatch.setenv("CRUCIBLE_MODE", "replay")

    def no_model(*args, **kw):
        raise AssertionError("replay started a model")

    monkeypatch.setattr(runner, "run_claude", no_model)
    b_dirs, (b,) = _forge(env, "b")
    assert b.status == a.status == "shipped" and b.ledger_keys == a.ledger_keys
    for rel in ("setter", "attacks", "judge.json", "repairs.log"):
        pa, pb = a_dirs.work / a.id / rel, b_dirs.work / b.id / rel
        files_a = (
            {p.relative_to(pa): p.read_bytes() for p in pa.rglob("*") if p.is_file()}
            if pa.is_dir()
            else {Path(): pa.read_bytes()}
        )
        files_b = (
            {p.relative_to(pb): p.read_bytes() for p in pb.rglob("*") if p.is_file()}
            if pb.is_dir()
            else {Path(): pb.read_bytes()}
        )
        assert files_a == files_b, rel


def test_replay_miss_rejects(env, monkeypatch):
    monkeypatch.setenv("CRUCIBLE_MODE", "replay")
    dirs, (cand,) = _forge(env)
    assert cand.status == "rejected" and cand.reject_gate == "setter"
    assert "ledger miss in replay" in cand.reject_reason and env.agents.calls == []


def test_rerun_skips_finished_and_only_reforges(env):
    dirs, (first,) = _forge(env)
    assert first.status == "shipped"
    _, again = _forge(env)
    assert again == [] and env.agents.calls.count("setter") == 1
    _, (redo,) = _forge(env, only="click-bytesize-type")
    assert (
        redo.status == "shipped" and env.agents.calls.count("setter") == 1
    )  # from the ledger
    with pytest.raises(KeyError):
        _forge(env, only="click-nope")
