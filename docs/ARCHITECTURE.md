# Architecture

> Written before the build, as the plan. Where it differs from what was
> built, [`TECHNICAL.md`](../TECHNICAL.md) describes the shipped pipeline.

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
    base.py              # RepoAdapter protocol (below; contract in docs/ADAPTERS.md)
    click.py             # full adapter
    python_lang.py       # Python and pytest knowledge click's hooks use
    click_codemap.py click_mutate.py python_probes.py   # click's code map, mutants, tamper probes
    zod.py jsoncpp.py    # full adapters; their tasks go to portability/<repo>/ (docs/adapters/)
    zod_*.py jsoncpp_*.py   # each one's language knowledge, code map, mutants, tamper probes
    baseline_only.py     # baseline-stage members only; jsoncpp.py reuses them, later hooks raise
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
repository is one adapter module, a config block and, where the shared files
do not fit, its own `templates/<name>/` and `prompts/<name>/`. The core names
no project, language, test runner or source layout: each such fact is a hook.
`docs/ADAPTERS.md` lists every member with its callers, click's
implementation and what a new repository must supply.

`RepoAdapter` (`crucible/adapters/base.py`) groups its members:

- **Facts**: `name`, `language`, `repo_url`, `license`, `base_commit`,
  `base_version`, `source_dirs`, `artifact_paths`, `app_dir`, `test_dir`,
  `clone`, `templates_dir` and `prompts_dir` (per-repository overrides),
  `expected_baseline_passed`, `subsystems`, `feature_test_glob`,
  `runner_log`, `container_test_command`, `forbidden_pattern`.
- **Checkouts and images**: `checkout`, `git_checkout`,
  `dockerfile_context`, `source_pathspecs`, `novelty_pathspecs`.
- **Running tests**: `test_command`, `parse_results`, `quick_test_command`,
  `host_env`, `host_test_argv`, `normalize_test_id`.
- **Hidden tests and the canary**: `feature_test_name`, `render_canary`,
  `test_in_file`, `test_names`, `tagged_for`, `names_used`.
- **Knowledge of the source**: `code_map`, `seed_ideas`, `defined_names`,
  `changed_symbols`, `foreign_imports`, `private_names`, `novelty_probes`,
  `mutate`, `tamper_probes`.

| | click | zod | jsoncpp |
| --- | --- | --- | --- |
| Language | Python | TypeScript | C++ |
| Install | `pip install -e .` | `pnpm install && pnpm build` | CMake configure and build |
| Tests | `pytest` (JUnit XML) | `vitest` (JUnit reporter) | `ctest` (JUnit output) |
| Mutation | Python `ast` | text or TypeScript AST operators | text operators |

The zod and jsoncpp columns are the guide's commands. Both adapters are full:
every stage runs for them, into their own output roots
(`make all REPO=zod OUT=portability/zod`), with their own prompts
(`prompts/<repo>/`) and verifier templates (`templates/<repo>/`). The
submission's `tasks/` stays click-only. How each one grades, and why, is in
`docs/adapters/zod.md` and `docs/adapters/jsoncpp.md`. The root
`evidence/baseline-zod/` and `evidence/baseline-jsoncpp/` are the earlier
baseline-only runs; every later stage uses the baseline under
`portability/<repo>/evidence/`.

## Data model

```python
class GateResult(BaseModel):
    gate: str  # "mutation"
    passed: bool
    metrics: dict[str, float | int | str]  # {"killed": 41, "total": 44}
    details_path: str | None  # file under evidence/ with the full output
    seconds: float


class Candidate(BaseModel):
    id: str  # "click-bytesize-type"
    slot: Slot  # subsystem, change_kind, interaction (the plan)
    title: str
    requirements: list[Requirement]  # id "R1".., text
    instruction_md: str
    solution_patch: str
    feature_tests: dict[str, str]  # file name -> content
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
    package_sha256: str  # hash of the task directory
    gates: list[GateResult]
    harbor: dict  # nop and oracle rewards per run
    wrong_patches: list[dict]  # name, origin, violates, reward
    second_solutions: list[dict]
    solve_rates: dict[str, str]  # model -> "2/3"
    difficulty: str
    provenance: dict  # models used, ledger keys, repairs, human_edits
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
