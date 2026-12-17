"""Load config/crucible.yaml and expose the project's directory layout."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "crucible.yaml"
TEMPLATES = ROOT / "templates"
PROMPTS = ROOT / "prompts"


def rel_to_root(path: str | Path | None) -> str | None:
    """A path under the repository as a repository-relative string, so files
    written to work/, tasks/ and evidence/ carry no host paths. Paths
    elsewhere (temp dirs) are returned unchanged."""
    if path is None:
        return None
    try:
        return str(Path(path).relative_to(ROOT))
    except ValueError:
        return str(path)


class Dirs(BaseModel):
    """Output directories. `out` lets `make replay` write a second copy of
    everything under dist/replay without touching the shipped tree."""

    out: Path = ROOT

    @property
    def work(self) -> Path:
        return self.out / "work"

    @property
    def tasks(self) -> Path:
        return self.out / "tasks"

    @property
    def rejected(self) -> Path:
        return self.out / "rejected"

    @property
    def evidence(self) -> Path:
        return self.out / "evidence"

    @property
    def report(self) -> Path:
        return self.out / "report"

    @property
    def repos(self) -> Path:
        return ROOT / "repos"  # clones are shared between the real run and replay

    @property
    def jobs(self) -> Path:
        return ROOT / "jobs"

    @property
    def ledger(self) -> Path:
        return ROOT / "ledger"  # replay reads the same ledger the run wrote


class HarborConfig(BaseModel):
    version: str = "0.25.*"
    runs: int = 3
    jobs_dir: str = "jobs"
    verifier_mode: str = "separate"


class RepoConfig(BaseModel):
    # Keys this model does not name (a test runner's version pin, say) belong
    # to one adapter, which reads them from `model_extra`.
    model_config = ConfigDict(extra="allow")

    url: str
    base_commit: str | None = None
    base_version: str | None = None
    license: str | None = None
    language: str
    base_image: str | None = None
    system_packages: list[str] = Field(default_factory=list)
    install: str | None = None
    source_dirs: list[str] = Field(default_factory=list)
    artifact_paths: list[str] = Field(default_factory=list)
    test_dir: str | None = None
    expected_baseline_passed: int | None = None


class AgentModels(BaseModel):
    setter: str | None = None
    ablator: str | None = None
    breaker: str | None = None
    judge: str | None = None
    repair: str | None = None
    solver: str | None = None


class AgentsConfig(BaseModel):
    runner: str = "claude-cli"
    effort: str = "medium"  # codex-cli only; the other backends use the host's
    models: AgentModels = Field(default_factory=AgentModels)
    solver_attempts: int = 2
    timeout_sec: int = 1800


class Budgets(BaseModel):
    repair_rounds: int = 2
    # One more repair after the last round, then every gate again on the
    # existing attack patches (no new breaker or solver call).
    closing_round: bool = True
    model_calls_per_candidate: int = 40
    docker_builds_in_parallel: int = 2
    candidates_in_parallel: int = 3


class MutationConfig(BaseModel):
    max_mutants: int = 60
    min_score: float = 0.85


class GatesConfig(BaseModel):
    determinism_runs: int = 3
    mutation: MutationConfig = Field(default_factory=MutationConfig)
    breaker: dict = Field(default_factory=lambda: {"min_patches": 8})
    tamper: dict = Field(default_factory=lambda: {"settle_seconds": 3})
    leak: dict = Field(default_factory=lambda: {"max_shared_line_chars": 30})
    judge: dict = Field(default_factory=lambda: {"min_score": 4})
    patch_size: dict = Field(
        default_factory=lambda: {"min_added_lines": 40, "max_added_lines": 250}
    )


class PlannerConfig(BaseModel):
    max_tasks_per_subsystem: int = 1
    require_all_change_kinds: bool = True
    min_interacting_tasks: int = 2


class CalibrationConfig(BaseModel):
    enabled: bool = False
    models: list[str] = Field(default_factory=list)
    attempts: int = 3


class LedgerConfig(BaseModel):
    dir: str = "ledger"
    mode: str = "record"


class Config(BaseModel):
    repo: str  # the adapter stages use when no --repo is given
    count: int = 5
    plan_count: int = 8
    seed: int = 20261206
    harbor: HarborConfig = Field(default_factory=HarborConfig)
    repos: dict[str, RepoConfig] = Field(default_factory=dict)
    agents: AgentsConfig = Field(default_factory=AgentsConfig)
    budgets: Budgets = Field(default_factory=Budgets)
    gates: GatesConfig = Field(default_factory=GatesConfig)
    planner: PlannerConfig = Field(default_factory=PlannerConfig)
    calibration: CalibrationConfig = Field(default_factory=CalibrationConfig)
    ledger: LedgerConfig = Field(default_factory=LedgerConfig)

    def repo_config(self, name: str | None = None) -> RepoConfig:
        return self.repos[name or self.repo]


@lru_cache(maxsize=1)
def load_config(path: str | None = None) -> Config:
    raw = yaml.safe_load(Path(path or CONFIG_PATH).read_text())
    return Config.model_validate(raw)


def ledger_mode() -> str:
    """record (default) or replay. Replay never calls a model."""
    return os.environ.get("CRUCIBLE_MODE", load_config().ledger.mode)
