"""Data model shared by every stage, gate and agent.

These classes are the contract between modules: a stage writes them as JSON
under work/, tasks/ or evidence/, and the next stage reads them back. Keep
field names stable; the report and the dashboard read them by name.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_serializer

ChangeKind = Literal["new-public-api", "extension", "behaviour-change"]
Depth = Literal["isolated", "paired", "cross-cutting"]
Size = Literal["small", "medium", "large"]
GateGroup = Literal["sound", "solvable", "strict", "specified", "distinct", "harbor"]
Priority = Literal["must", "should", "could"]
Status = Literal["draft", "shipped", "rejected"]


class Slot(BaseModel):
    """One cell of the design space the variation planner fills."""

    id: str  # "s01"
    subsystem: str  # an adapter subsystem key, e.g. "param-types"
    change_kind: ChangeKind
    depth: Depth
    size: Size  # small: 4-6 requirements, medium: 7-9, large: 10+
    idea: str = ""  # seed idea handed to the setter; it may choose another
    avoid: list[str] = Field(default_factory=list)  # names other slots claim


class Requirement(BaseModel):
    id: str  # "R1"
    name: str
    text: str


class GateResult(BaseModel):
    """Outcome of one gate on one candidate. Gates never raise for an
    expected failure: they return passed=False with the reason in metrics."""

    gate: str  # "G7 mutation" style id + name, see docs/VALIDATION_AND_QUALITY.md
    group: GateGroup
    priority: Priority
    passed: bool
    metrics: dict[str, float | int | str | bool | None] = Field(default_factory=dict)
    details_path: str | None = None  # file under the candidate or evidence dir
    seconds: float = 0.0
    skipped: str | None = None  # set when the gate did not run, with the reason

    @field_serializer("details_path")
    def _portable(self, path: str | None) -> str | None:
        from crucible.config import rel_to_root

        return rel_to_root(path)


class ScenarioResult(BaseModel):
    """One run of a task's own verifier (tests/test.sh + grade.py) against
    the baseline with an optional patch applied. Produced by crucible.sandbox."""

    scenario: str  # "nop", "oracle#1", "wrong:r05_sign", "mutant:m017", ...
    patch_name: str | None = None
    applied: bool = True  # False when the patch did not apply
    timed_out: bool = False
    reward: float | None = None  # None: no reward file (crash, timeout, no apply)
    reason: str = ""
    f2p_passed: int | None = None
    f2p_total: int | None = None
    f2p_failed: list[str] = Field(default_factory=list)
    p2p_failed: list[str] = Field(default_factory=list)  # first 20 only
    p2p_failed_count: int = 0
    regression_ok: bool | None = None
    canary_ok: bool | None = None
    status_digest: str | None = None  # sha256 of {test id: status}
    statuses: dict[str, str] | None = None  # full map, only when asked for
    # First line of the runner's log (adapter.runner_log): "<runner> runs as: nobody"
    runs_as: str | None = None
    seconds: float = 0.0


class Candidate(BaseModel):
    """A task under construction. Lives at work/<id>/candidate.json."""

    id: str  # "<adapter name>-<slug>"
    slot: Slot
    title: str = ""
    summary: str = ""
    category: str = ""
    change_kind: ChangeKind | None = None
    requirements: list[Requirement] = Field(default_factory=list)
    changed_symbols: list[str] = Field(default_factory=list)
    novelty_probes: list[str] = Field(default_factory=list)
    expected_changes: list[dict[str, str]] = Field(default_factory=list)
    feature_test_file: str = ""  # adapter.feature_test_name(slug)
    canary_nonce: str = ""
    fail_to_pass: list[str] = Field(default_factory=list)
    pass_to_pass_count: int = 0
    canary: list[str] = Field(default_factory=list)
    gates: list[GateResult] = Field(default_factory=list)
    repairs: list[dict[str, str]] = Field(default_factory=list)  # round, gate, change
    ledger_keys: list[str] = Field(default_factory=list)
    status: Status = "draft"
    reject_gate: str | None = None
    reject_reason: str | None = None


class Certificate(BaseModel):
    """Ships with every task as certificate.json. Harbor ignores it."""

    task_id: str
    base_commit: str
    repository: str
    package_sha256: str  # hash of the task directory without certificate.json
    slot: Slot
    gates: list[GateResult]
    harbor: dict = Field(default_factory=dict)  # lint + nop/oracle rewards per run
    wrong_patches: list[dict] = Field(
        default_factory=list
    )  # name, origin, violates, reward, caught_by
    tamper_probes: list[dict] = Field(default_factory=list)
    mutation: dict = Field(default_factory=dict)  # total, killed, score, survivors
    second_solutions: list[dict] = Field(default_factory=list)  # model, reward, differs
    judge: dict = Field(default_factory=dict)
    solve_rates: dict[str, str] = Field(default_factory=dict)  # model -> "2/3"
    difficulty: str = "unknown"
    calibration: dict = Field(default_factory=dict)  # models, rates, ledger keys
    provenance: dict = Field(
        default_factory=dict
    )  # models, ledger keys, repairs, human_edits
