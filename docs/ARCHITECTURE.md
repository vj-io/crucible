# Architecture

## Pipeline

```mermaid
flowchart TD
    A[Repository + pinned commit] --> B[Baseline: build image, run suite x3]
    B --> C[Code map via adapter]
    C --> D[Variation planner: pick slots in the design space]
    D --> E[Setter: requirements, reference patch, tagged tests]
    E --> F{Novelty and scope gates}
    F -- reject --> R[(rejected/ with reason)]
    F -- pass --> G[Derive test lists; pre-gate: nop, oracle, determinism]
    G --> H[Attack: ablation, mutation, breaker, tamper probes]
    H -- survivor found --> S[Strengthen tests] --> G
    H -- none survive --> I[Blind solver: second solution from instruction only]
    I -- fails, spec gap --> T[Repair instruction] --> G
    I -- scores 1.0 --> J[Judge: clarity, realism, leak, interface]
    J --> K[Package for Harbor 0.25]
    K --> L[harbor lint; nop and oracle x3]
    L --> M[Set checks: cross-task matrix, variation]
    M --> N[Certificates, funnel, dashboard]
    G -- fail after 2 repairs --> R
    L -- fail --> R
```

Two tiers of validation keep it fast:

- **Tier 1, the pre-gate.** Runs the task's own `test.sh` and `grade.py`
  against a throwaway checkout on the host. About 7 seconds per scenario for
  click. Every attack patch is scored here.
- **Tier 2, Harbor.** The official commands inside Docker. Slower, and the
  ground truth. Every shipped task passes it three times.

A patch that matters (the reference, the second solution, any wrong patch
that scored above 0.9) is also scored in tier 2 by copying the task to a
temp directory, swapping that patch in as `solution/solution.patch`, and
running the `oracle` agent. That gives a Harbor-grounded score for any patch
without putting a model API key in a container.

## Modules

```
crucible/
  cli.py                 # crucible <stage> ...; one subcommand per stage
  config.py              # loads config/crucible.yaml into pydantic models
  ledger.py              # record/replay store for model calls
  models.py              # Candidate, GateResult, Certificate
  adapters/
    base.py              # RepoAdapter protocol (below)
    click.py             # full adapter
    zod.py, jsoncpp.py   # baseline stage only, unless time allows
  stages/
    baseline.py          # F1
    codemap.py           # F2
    plan.py              # F3 variation planner
    setter.py            # F4
    lists.py             # F7 (from tools/make_test_lists.py)
    package.py           # F14 templates -> tasks/<id>/
    harbor.py            # subprocess wrapper for harbor lint/run; parses results
    calibrate.py         # F18
    report.py            # F16
  gates/
    novelty.py scope.py pregate.py determinism.py traceability.py leak.py
    ablation.py mutation.py breaker.py tamper.py second_solution.py judge.py
    harbor_matrix.py cross_task.py variation.py
  agents/
    runner.py            # the only place that shells out to the `claude` CLI
    setter.py breaker.py solver.py judge.py repair.py
  sandbox.py             # throwaway checkouts; runs untrusted code unprivileged
templates/               # task package templates (in this kit)
prompts/                 # agent prompts (in this kit)
tasks/                   # shipped Harbor packages (generated)
work/<candidate_id>/     # in-progress candidates (generated)
rejected/<candidate_id>/ # rejected candidates + reason.json (generated)
evidence/                # gate results, harbor job outputs, ledger index
ledger/                  # recorded model calls
```

## Repository adapter

Everything that depends on the repository lives behind this interface. A new
repository is one new file plus a config block.

```python
class RepoAdapter(Protocol):
    name: str                    # "click"
    language: str                # "python"
    repo_url: str
    license: str                 # SPDX id, copied into task.toml
    source_dirs: list[str]       # ["src/click"]; becomes the artifact path
    test_dir: str                # "tests"

    def dockerfile_context(self) -> dict: ...
        # base image, system packages, install command, pinned test deps
    def test_command(self, junit_path: str) -> list[str]: ...
        # ["python", "-m", "pytest", "tests", "-p", "no:cacheprovider", "-q", f"--junitxml={junit_path}"]
    def parse_results(self, report_path: str) -> dict[str, str]: ...
        # test id -> passed | failed | error | skipped
    def code_map(self, checkout: Path) -> CodeMap: ...
        # public symbols, modules, test-to-module coverage hints
    def mutate(self, checkout: Path, patch: Patch) -> Iterable[Mutant]: ...
        # mutants of the lines the patch adds
    def novelty_probes(self, candidate: Candidate) -> list[str]: ...
        # strings to search for at baseline and upstream (new names, flags)
    def host_env(self, checkout: Path) -> dict[str, str]: ...
        # how to run tests against a checkout on the host (PYTHONPATH=...)
```

| | click | zod | jsoncpp |
| --- | --- | --- | --- |
| Language | Python | TypeScript | C++ |
| Install | `pip install -e .` | `pnpm install && pnpm build` | CMake configure and build |
| Tests | `pytest` (JUnit XML) | `vitest` (JUnit reporter) | `ctest` (JUnit output) |
| Mutation | Python `ast` | text or TypeScript AST operators | text operators |

The zod and jsoncpp columns are the guide's commands. Nothing in this kit
has run them. The baseline stage is the test of an adapter: if
`crucible baseline --repo zod` passes three times, the adapter works that
far.

## Data model

```python
class GateResult(BaseModel):
    gate: str                 # "mutation"
    passed: bool
    metrics: dict[str, float | int | str]   # {"killed": 41, "total": 44}
    details_path: str | None  # file under evidence/ with the full output
    seconds: float

class Candidate(BaseModel):
    id: str                   # "click-bytesize-type"
    slot: Slot                # subsystem, change_kind, interaction (the plan)
    title: str
    requirements: list[Requirement]   # id "R1".., text
    instruction_md: str
    solution_patch: str
    feature_tests: dict[str, str]     # file name -> content
    canary_nonce: str
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    gates: list[GateResult]
    repairs: int
    status: Literal["draft", "shipped", "rejected"]
    reject_reason: str | None

class Certificate(BaseModel):
    task_id: str
    base_commit: str
    package_sha256: str       # hash of the task directory
    gates: list[GateResult]
    harbor: dict              # nop and oracle rewards per run
    wrong_patches: list[dict] # name, origin, violates, reward
    second_solutions: list[dict]
    solve_rates: dict[str, str]       # model -> "2/3"
    difficulty: str
    provenance: dict          # models used, ledger keys, repairs, human_edits
```

## Ledger: record and replay

Every model call goes through `ledger.call(agent, model, prompt, inputs)`.

- The key is the SHA-256 of the agent name, model name, prompt text and
  inputs.
- **Record mode** (default): run the call, store the output at
  `ledger/<key>.json` with model name, token counts, duration and time.
- **Replay mode** (`CRUCIBLE_MODE=replay`): read the stored output. A
  missing key is an error; nothing calls a model.

This is what lets a judge re-run the whole pipeline without keys and get the
same task packages. It is also the cost report and the declaration of which
models were used. Never store keys or environment dumps in it.

Gates are deterministic given their inputs, so replay plus the gates
reproduces the packages. If any step uses randomness (mutant sampling, the
canary nonce), it takes its seed from the config and the candidate id.

## Sandbox

Generated patches are untrusted code.

- Each run gets a fresh directory: `git archive <commit> | tar -x`, then
  `git apply`.
- Tests run as an unprivileged user when the gate runs as root. `test.sh`
  does this itself.
- The gate process never imports the project under test. It locates it with
  `importlib.util.find_spec` and aborts if the path is not the checkout.
  Both rules exist because their absence produced false results while this
  kit was being built; see `examples/evidence/.../README.md`.
- No scenario name goes into a path that ends up in `PYTHONPATH`.

## Agents

All agents run through `agents/runner.py`, which wraps the `claude` CLI in
headless mode. Check `claude --help` for the current flags; the kit does not
assume them.

| Agent | Sees | Produces | Model |
| --- | --- | --- | --- |
| Setter | code map, slot, baseline checkout | requirements, instruction, patch, tagged tests | strongest |
| Breaker | instruction, reference patch, tests | wrong-but-plausible patches, each tagged with the requirement it violates | strongest |
| Solver | baseline checkout and `instruction.md` only | a patch | a different tier from the setter |
| Judge | instruction, tests, patch, gate results | rubric scores, spec-gap verdicts | strongest |
| Repair | the failing gate's output | revised tests or instruction | strongest |

The solver's working directory must contain nothing but the checkout and the
instruction. Give it no access to `work/`, `tasks/` or the ledger.

## CLI

```
crucible baseline  --repo click
crucible plan      --repo click --count 8        # plan more than you ship
crucible forge     --repo click [--candidate ID]
crucible package   [--candidate ID]
crucible harbor    [--task ID] --runs 3
crucible calibrate [--task ID] --models M1,M2 --attempts 3
crucible report
crucible verify    # gates only, on tasks/, no model calls
crucible audit     # novelty re-check against upstream HEAD
crucible all       --repo click --count 5
```

Plan eight candidates to ship five: some will be rejected, and the rejection
log is part of the evidence.

## Concurrency and caching

- Candidates are independent: run them in a process pool sized to the
  machine, with Docker builds limited to two at a time.
- One base image per repository, built once in the baseline stage and reused
  by every task's `FROM` chain if build time becomes a problem. Keep the
  task Dockerfiles self-contained in the shipped packages regardless: a
  judge builds each one from scratch.
- Gate results are cached by a hash of the candidate's content. A repair
  changes the hash and re-runs only that candidate.
