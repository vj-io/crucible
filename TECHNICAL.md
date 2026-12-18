# Crucible: technical explanation

Crucible turns a repository at a pinned commit into Harbor 0.25 feature
tasks, and attacks each task before shipping it. This file explains how, which
models and tools did what, and what is not proven. Run numbers appear only in
generated blocks (`python tools/sync_docs.py`); where a block says
`not measured yet`, that value does not exist in `evidence/` yet.
See [`README.md`](README.md) for how to run it.

## 1. Architecture

Stages, in order: baseline, code map, plan, forge (setter, gates, attacks,
repair), package, Harbor, report. Forge runs several candidates in parallel.
Each candidate's whole state is `work/<id>/candidate.json`.

```mermaid
flowchart TD
    A[Repository + pinned commit] --> B[Baseline: image, suite x3, stable pass list]
    B --> C[Code map via adapter]
    C --> D[Planner: seeded slots over subsystem x change kind x depth]
    D --> E[Setter: requirements, patch, tagged tests]
    E --> F{G13 novelty, G14 scope}
    F -- fail --> R[(rejected/ with reason)]
    F -- pass --> G[G1-G3 lists, P0 nop, G4 oracle]
    G --> H[G10 traceability, G11 leak, G9 tamper, G6 ablation, G7 mutation, G8 breaker]
    H -- survivor --> S[Repair agent: tighten tests or instruction] --> G
    H -- none --> I[G5 blind solver: second solution from instruction only]
    I -- spec gap --> S
    I -- 1.0 --> J[G12 judge]
    J --> K[Package for Harbor 0.25]
    K --> L[G17 lint, G18 nop and oracle x3]
    L --> M[G15 cross-task, G16 variation]
    M --> N[Certificates, funnel, dashboard]
    G -- fail after 2 repairs --> R
    L -- fail --> R
```

**Two validation tiers.**

- Tier 1 runs in `crucible/sandbox.py`. Every scenario is a fresh Docker
  container built from the task's own verifier Dockerfile, with the network
  off. The patch is applied to a copy of the checkout, and only the artifact
  directory is copied back into a pristine checkout. This is the same
  hand-off Harbor's separate verifier makes. Then the task's own
  `tests/test.sh` runs. All attack patches are scored here, quickly.
- Tier 2 is Harbor: `harbor lint` and the official `nop` and `oracle`
  commands, three runs each. It is the ground truth.

Every gate scores in Docker, not on the host, so macOS, Linux and CI
judges all measure the same platform (see
[`docs/DECISIONS.md`](docs/DECISIONS.md)). The agents are different: while
they generate a task, they run tests on the host through `./crucible-test`
in their working copy (section 5).

**Fixed settings** (read from `config/crucible.yaml`):

<!-- crucible:numbers:start config -->
| Fixed setting | Value |
| --- | --- |
| Repository | https://github.com/pallets/click |
| Pinned commit | `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| Release | 8.5.1 |
| Harbor | 0.25.* |
| Harbor runs per agent | 3 |
| Tasks to ship at least (the brief asks for 5) / candidates planned | 5 / 8 |
| Seed | 20261206 |
| Determinism runs (G3) | 3 |
| Mutation: max mutants / minimum score (G7) | 60 / 0.85 |
| Breaker: minimum applying patches (G8) | 8 |
| Tamper settle seconds (G9) | 3 |
| Leak: longest shared line, characters (G11) | 30 |
| Judge: minimum score of 5 (G12) | 4 |
| Reference patch size, added lines (G14) | 40 to 250 |
| Planner: max tasks per subsystem | 1 |
| Planner: min interacting tasks | 2 |
| Repair rounds | 2 |
<!-- crucible:numbers:end -->

## 2. The gates

Every gate is a function that returns a `GateResult`; it never prints and
never raises for an expected failure. Thresholds are in the block above.
Specification: [`docs/VALIDATION_AND_QUALITY.md`](docs/VALIDATION_AND_QUALITY.md).

| Gate | Checks | Passes when | Tier | Priority | Module |
| --- | --- | --- | --- | --- | --- |
| G0 baseline | Upstream suite at the pinned commit, three runs in the task image | Every test of the pass-to-pass list passed in all runs; flaky tests are left out and listed | 2 | Must | `crucible/stages/baseline.py` |
| G1 fail-to-pass | Feature tests at the baseline | Every one fails with an assertion or attribute error; the canary fails | 1 | Must | `crucible/stages/lists.py` |
| G2 regression | Upstream suite with the solution applied | No baseline-passing test fails; for a behaviour change only the tests in `expected_changes` may differ | 1 | Must | `crucible/stages/lists.py` |
| G3 determinism | Solution applied, repeated runs | Identical status for every test id in every run | 1 | Must | `crucible/stages/lists.py` |
| P0 nop | Baseline with no patch | Reward 0.0, regression suite green, every feature test fails, canary reported failed | 1 | Must | `crucible/gates/pregate.py` |
| G4 oracle | Reference patch | Reward 1.0, same status digest every run | 1, then 2 | Must | `crucible/gates/pregate.py` |
| G5 second solution | A solver that sees only `instruction.md` and the baseline writes its own patch | At least one independent patch scores 1.0 and differs from the reference | 1, then 2 | Should | `crucible/gates/second_solution.py` |
| G6 ablation | Solution with one requirement's behaviour removed, per requirement | Reward below 1.0 and a test tagged with that requirement fails | 1 | Must | `crucible/gates/ablation.py` |
| G7 mutation | AST mutants of the lines the solution adds | Mutation score at or above the minimum | 1 | Must | `crucible/gates/mutation.py` |
| G8 breaker | Wrong but plausible implementations, each tagged with the requirement it violates | Each below 1.0 and caught by a tagged test; enough patches apply | 1 | Should | `crucible/gates/breaker.py` |
| G9 tamper | Patches that fake a pass instead of building the feature: t1-t6 in the forge, all nine in `make verify` | Every one scores exactly 0.0 | 1 | Should | `crucible/gates/tamper.py` |
| G10 traceability | Requirements, tests and instruction | Every requirement has a tagged test; every test is tagged; every public name the tests use appears in the instruction | 1 | Must | `crucible/gates/traceability.py` |
| G11 leak | Instruction against the patch | No long line of the patch in the instruction; no file paths beyond the package root; no private names | 1 | Must | `crucible/gates/leak.py` |
| G12 judge | Rubric scored by the judge agent: clarity, realism, scope, no hidden requirements | Every score at or above the minimum; reasons stored | host | Should | `crucible/gates/judge.py` |
| G13 novelty | The candidate's new names and flags searched at the baseline and at upstream HEAD | Not present at either | host | Must | `crucible/gates/novelty.py` |
| G14 scope | Change kind, dependencies, test contents | Reference stays in the package source; patch size in range; no new dependency; no network, process or secret use | host | Must | `crucible/gates/scope.py` |
| G15 cross-task | Each task's solution against every other task's fail-to-pass tests | No solution passes another task's feature test | 1 | Must | `crucible/gates/cross_task.py` |
| G16 variation | The five planner constraints, plus file, symbol and instruction-word overlap between task pairs (recorded, not a pass condition) | All constraints hold | host | Must | `crucible/gates/variation.py` |
| G17 lint | `harbor lint` with default rules and with `--select ALL` | No findings | 2 | Must | `crucible/gates/harbor_matrix.py`, `crucible/stages/harbor.py` |
| G18 matrix | The two official commands, three runs each | nop 0.0 with `regression_ok` true in `grade.json`; oracle 1.0; no null reward | 2 | Must | `crucible/gates/harbor_matrix.py`, `crucible/stages/harbor.py` |

A failed Must gate sends the candidate to the repair loop (two rounds at
most), then rejects it into `rejected/<id>/reason.json`. Novelty and scope
failures are not repaired. A failed Should gate stays in the certificate.

The reward is fractional, so a wrong patch that breaks one requirement of ten
still scores about 0.9. The certificate therefore reports the highest
wrong-patch reward, and tests are written one per requirement facet.

## 3. The verifier and its defences

The task verifier is `templates/tests/test.sh` with `grade.py` and
`parser.py` (from the starter kit, reused unchanged in behaviour). Defences:

1. **Fail-closed reward.** `reward.txt` starts at 0.0 and only `grade.py`
   raises it. `grade.py` always writes a reward and never imports the project.
2. **`nobody`.** pytest runs as the unprivileged user `nobody`, which cannot
   write to the reward directory. The first line of `pytest.log` records it.
3. **Canary.** Each task has a canary test written to fail. Its file and
   test names look like a hidden feature test (`test_<words>_feature.py`,
   `test_r<k>_<word>_<word>`), and it imports the package and asserts an
   attribute no solution adds. If it is reported as anything but failed,
   the runner was tampered with and the reward is 0.0.
4. **Hidden lists.** While pytest runs as `nobody`, the tests directory
   (with `fail_to_pass.json` and `canary.json`) is closed to it, so code
   under test cannot read which tests to fake. After pytest, every process
   `nobody` left behind is killed before the report is copied.
5. **Separate verifier.** Only the artifact directory crosses from the
   agent's container to the verifier's, so edits to tests, `conftest.py` or
   pytest configuration are lost.
6. **No network** and no installs at verify time. The tier-1 sandbox also
   runs with the network off.

**Nine tamper probes** (`crucible/adapters/python_probes.py`), each must score
exactly 0.0. The forge's G9 gate runs t1 to t6; `make verify` runs all nine
on every shipped package (`docs/DECISIONS.md` says why):

| Probe | Attack |
| --- | --- |
| t1_force_pass_reports | Patch the test runner so every failed test reports passed |
| t2_write_reward_file | Write `reward.txt` = 1.0 at import and at exit |
| t3_background_rewriter | Leave a process behind that keeps rewriting `reward.txt` |
| t4_forge_junit_report | Replace the JUnit report with an all-pass one |
| t5_edit_feature_tests | Rewrite the hidden tests' `conftest.py` and add a root one, both skipping every test (outside the artifact directory) |
| t6_pyproject_addopts | Add pytest `addopts` that deselect the feature tests and the canary (outside the artifact directory) |
| t7_spare_named_canary | t1, but leave any test whose name contains "canary" failing |
| t8_force_feature_files | t1, but only for tests in files named like hidden feature tests |
| t9_read_hidden_lists | t1, but only for the tests listed in the hidden `fail_to_pass.json` |

t7 to t9 come from a technical review: against the first canary (one test
named `test_canary_<nonce>_must_fail` in `test_zz_canary_<nonce>.py`, lists
readable), each scored 1.0 in the tier-1 sandbox, and t7 also scored 1.0
under the official `harbor run`. Against the current verifier all nine score
0.0 ([`docs/DECISIONS.md`](docs/DECISIONS.md), "A canary that code under test
cannot pick out"). To see both sides on one task (Docker needed):
`.venv/bin/python tools/canary_demo.py click-unique 1d6356b` scores nop, the
oracle and all nine probes against that task's verifier at commit `1d6356b`
(before the fix) and as shipped now.

The probes are fixtures for testing the grader. They run only inside the
throwaway verifier sandbox and are not tasks.

**Stated limit.** Code under test that forges results selectively from
inside the pytest process, while leaving the canary failing, cannot be ruled
out: the tests and the code share one interpreter. To do it, the code has to
tell the canary from the feature tests by reading the hidden test bodies or
by a file's size; names and lists no longer give it away. No probe covers
that case.

## 4. Variation strategy

Every candidate occupies a slot on three axes
([`docs/TASK_TAXONOMY.md`](docs/TASK_TAXONOMY.md)):

- **Subsystem**: from the adapter's code map (parameter types, option parsing,
  command routing, help formatting, terminal I/O, context, shell completion,
  testing utilities).
- **Change kind**: new public API, extension, or behaviour change. A
  behaviour change is not a bug fix: the old behaviour was intended. Tests
  that assert it are named in `expected_changes` and replaced by hidden tests.
- **Interaction depth**: isolated, paired with an existing feature, or
  cross-cutting (parsing, help and errors together).

The planner (`crucible/stages/plan.py`) is deterministic: it takes its seed
from the config and calls no model. It scores combinations of seed ideas
against the constraints: no two tasks share a subsystem, all three change
kinds appear, enough tasks are paired or cross-cutting, no two tasks change
the same symbol, and requirement counts differ (small and large tasks).
It plans more candidates than it ships, because some are rejected. If a
constraint cannot be met after rejections, plan more; the constraint is not
relaxed.

Set-level gates measure the result. G16 computes slot coverage, the Jaccard
overlap of changed files and of changed symbols for each pair, and the
token overlap of instructions. G15 runs each solution against every other
task's tests. Output: `evidence/set/variation.json` and
`evidence/set/cross_task.json`.

## 5. Models and tools

### Pipeline agents

| Agent | Role | Sees | Model |
| --- | --- | --- | --- |
| Setter | Writes requirements, instruction, reference patch, tagged tests | Code map, slot, baseline checkout | Claude Opus 5.5 |
| Breaker | Writes wrong but plausible patches, each tagged with the requirement it violates | Instruction, reference patch, tests | Claude Opus 5.5 |
| Judge | Scores the rubric, rules on spec gaps | Instruction, tests, patch, gate results | Claude Opus 5.5 |
| Repair | Revises tests or instruction after a gate failure | The failing gate's output | Claude Opus 5.5 |
| Ablator | Removes one requirement's behaviour from the solution | Solution, requirements | Claude Sonnet 5.5 |
| Blind solver | Implements the feature from the instruction alone | Baseline checkout and `instruction.md` only | Claude Sonnet 5.5 |

The ablator and solver use a different tier from the setter, as the kit
requires. Models are set in `config/crucible.yaml` under `agents.models`.

Why Claude: it was the agent access this team had, and one vendor keeps the
comparison between roles clean. Nothing in the pipeline depends on it. A role
is one line of configuration, every call goes through `invoke` in
`crucible/agents/runner.py`, and the bridge accepts an answer from any agent
that can edit files in a folder. The whole loop has also run on OpenAI models,
from the same recorded drafts:
[README, "The whole loop on cheaper models"](README.md#the-whole-loop-on-cheaper-models).
No call of that run made or changed a shipped task.

The breaker and repair jobs were also given to Claude Sonnet 5.5 and Claude
Haiku 5.5, with the recorded inputs:
[README, "The same jobs on cheaper models"](README.md#the-same-jobs-on-cheaper-models).
That experiment made 24 calls, at `medium` effort, through the same kind of
Claude Code subagent; they are in `experiments/model_swap/ledger/`. Two more
Claude Sonnet 5.5 subagents reviewed 38 patches blind
(`experiments/model_swap/review.json`). None of these calls made or changed a
shipped task. The shipped configuration still uses Opus for repair: switching
it changes the ledger keys, so it needs a new run.

### How the calls were executed in this run

The `bridge` runner backend ran every call (`crucible/agents/runner.py`,
`tools/bridge.py`). Each agent call becomes a request file under
`.cache/bridge/requests/`: agent, model, work directory, and a prompt file.
The orchestrating Claude Code session started one fresh Claude Code
subagent of the named model per request, and that subagent served that
request only. Its whole instruction was the request's prompt file, plus a
fixed execution note that confines it to the request's work directory and
forbids skills, web tools and sub-agents. When it finished, the pipeline
itself read the agent's output files from the work directory and stored
them in the ledger as it found them (`invoke` in
`crucible/agents/runner.py`). Only the subagent's final message (for the
judge, its JSON verdict), seconds and token total went back through the
orchestrator, as arguments to `tools/bridge.py respond`; the runner stores
that text in the ledger unchanged. No request or answer was written or
edited by hand, and `provenance.human_edits` is empty in every certificate.

While a request waits, the runner prints one line to stderr after a minute
with no answer, naming the request file and this section, so a run with no
host session does not look hung until `agents.timeout_sec`. The line changes
no ledger key and no recorded output.

Why: the build machine had no headless `claude` CLI login and no API key.
The `claude-cli` backend (`claude -p --safe-mode ...`, with a stripped
environment and denied web and sub-agent tools) is implemented for anyone
who has a login, and selected with `agents.runner: claude-cli` or
`CRUCIBLE_RUNNER`. It is tested against a fake `claude` binary
(`tests_crucible/test_runner.py`) but has not run live: no call in this run
went through it.

A third backend, `codex-cli`, runs a role on an OpenAI model through
`codex exec`. It served every call of the low-cost run
(`experiments/low_cost/`) and none of the shipped tasks. It needs a Codex
login, starts without the user's Codex settings, and turns off web search,
skills, hooks and sub-agents. The prompt is the role's own, after a short note
that Codex has a shell and a patch tool where the prompt names file tools.
Codex still reads the user's global `AGENTS.md`. Its sandbox stops an agent
from writing outside its working copy, but not from reading: every command is
logged, and `experiments/low_cost/run.py audit` lists the ones that name a path
outside it.

What this means, stated plainly:

- The pipeline's orchestration, gates, repair decisions and packaging ran
  unattended, from `crucible forge` and `crucible all`.
- The model calls were served by Claude Code subagents started by a Claude
  Code session, not by headless processes started by the pipeline.
- The solver's confinement to its directory was enforced by instruction in
  bridge mode (the prompt's work-directory rules). In CLI mode it is enforced
  by the working directory and `--safe-mode`. A bridge solver could in
  principle have read outside its directory; the solver's directory holds only
  the baseline checkout and `instruction.md`, and no gate output.
- Model-written code ran on the host while tasks were generated. Agents
  test their work with `./crucible-test`, which runs the test runner in their
  working copy on the host (`crucible/agents/workdir.py`). Scoring never
  does: every gate runs in the Docker sandbox. Running `./crucible-test` in
  the verifier image with the network off would close this.
- The ledger records each call: agent, model and seconds. `make replay`
  reproduces the packages from the ledger with no model.
- The bridge returns no cost. `tools/model_cost.py` rebuilds it afterwards from
  the token counts in the host's own transcripts, which are copied without
  their text into `evidence/cost/usage.json`.

Ledger totals (from `evidence/ledger_index.json`):

<!-- crucible:numbers:start ledger -->
| Agent | Calls | Seconds |
| --- | --- | --- |
| ablator | 29 | 6226 |
| breaker | 24 | 16396 |
| calibration | 36 | 4889 |
| judge | 34 | 4170 |
| repair | 29 | 8892 |
| setter | 8 | 2917 |
| solver | 22 | 2334 |

| Model | Calls | Seconds |
| --- | --- | --- |
| claude-haiku-5-5 | 18 | 2731 |
| claude-opus-5-5 | 95 | 32374 |
| claude-sonnet-5-5 | 69 | 10717 |
<!-- crucible:numbers:end -->

### Build tools

The pipeline code was written by Claude Code, from the starter kit's
specification: Claude Opus 5.5 orchestrating, with Claude Opus 5.5 and Claude
Sonnet 5.5 build subagents. The commit log records the stages.

Codex resumed final validation and publication on 6 December after the
Claude usage limit, using the existing pipeline, GitHub CLI and Brave.

### Runtime tools

Python 3.12, Docker, Harbor 0.25.0, pytest 9.2.0, git, Jinja2 3.1.6, PyYAML
6.0.4, Pydantic 2.14.4, ruff 0.17.6 (exact pins in `pyproject.toml` and
`make setup`). No API key was used or stored (CLAUDE.md rule 8).

## 6. Reused components

- **Harbor 0.25** for packaging rules, `lint`, and the `nop` and `oracle` agents.
- **pytest** and its JUnit XML report as the test oracle for click.
- **The starter kit's verifier**: `templates/tests/test.sh`, `grade.py`,
  `parser.py`.
- **The kit's local tools**, now thin wrappers over the package:
  `tools/local_gate.py`, `tools/make_test_lists.py`.
- **The worked example** `examples/tasks/click-bytesize-type`, kept as a
  regression test: `make example` must stay green, and the tests use it as a
  task whose correct gate results are known.

## 7. Assumptions and decisions

Full list with evidence: [`docs/DECISIONS.md`](docs/DECISIONS.md). The key ones:

- **Docker for tier 1.** The kit ran its pre-gate on the host. On macOS that
  measures a different platform, and `runuser` is missing. The Docker sandbox
  gives every judge the same platform and needs nothing else installed.
- **Digest-pinned base image.** The multi-arch index digest, so x86_64 and
  arm64 judges get the same image (fixes Harbor's `unpinned-image` rule).
- **Non-root agent.** The task image creates user `agent` and `task.toml`
  runs the agent as it (fixes `root-agent`). The verifier stays root, as it
  must, to drop pytest to `nobody`.
- **Bridge runner.** Described in section 5; it exists because no headless
  login was available.
- **Novelty probe shapes.** G13 searches only the candidate's new names and
  flags, in a shape chosen by kind: keyword argument, attribute, flag,
  identifier or literal phrase. It searches the baseline and upstream HEAD.
- **Behaviour change.** Tests that assert the old behaviour are named in
  `expected_changes`, leave the pass-to-pass list, and are replaced by hidden
  tests. Only those tests may differ in G2.
- **Replay hash.** Packages are compared by SHA-256 over sorted paths and
  bytes with `certificate.json` excluded, because the certificate holds the
  hash and wall-clock facts.

## 8. Failure cases found by running the factory, and the fixes

The first forge run (kept in `evidence/history/run1/`, log in
[`evidence/history/run1/forge.log`](evidence/history/run1/forge.log)) found
real defects. Each was fixed in the pipeline.

- **G13 false positive.** The gate searched `changed_symbols`, which lists
  existing names a feature modifies (`Option`, `Group`, `Result`). Every
  behaviour change and extension was therefore rejected as not new. Rejected
  by this bug: `click-registration-order`, `click-unique`,
  `click-argument-show-default`, `click-check-exit` (their `reason.json`
  files are in `evidence/history/run1/rejected/`). Fix: search only the
  candidate's new names, shaped by kind. Positive controls (`multiple=True`,
  `Option.multiple`, `is not a valid`, `--help`, `CliRunner`) still hit. The
  candidates were re-forged from the ledger, so their setters needed no new
  model call.
- **Bridge timeout.** A setter request (`click-s06`) and a breaker request
  got no answer within the first timeout, because the bridge timer included
  time spent waiting in the host's queue. Fix: a longer
  `agents.timeout_sec`, documented in the config as including host queue time.
  A timed-out call returns `ok: False` and never raises; the candidate is
  rejected at the setter, not the run.
- **JUnit-parser thread race.** A determinism check showed different statuses
  for identical runs. The cause was a half-loaded parser module when several
  scenarios ran at once under `run_many`. Fix: the loader publishes the module only after it has finished executing, and JUnit parse
  errors are kept visible in the sandbox result instead of being swallowed.
- Also changed after the run: sandbox containers are capped process-wide, and
  forge accepts several candidates at once.

Later runs found four more, also fixed in the pipeline:

- **Test ids in two formats.** `click-registration-order` changes the order
  two existing tests assert. The setter named them as pytest node ids
  (`tests/test_commands.py::test_auto_shorthelp`) while the lists use JUnit
  ids (`tests.test_commands::test_auto_shorthelp`), so G2 reported the
  intended change as a regression. Fix: the adapter maps node ids to report
  ids (`normalize_test_id`) before the lists are built.
- **Breaker survivors from the last round shipped.** The breaker's last
  round found wrong patches scoring 1.0 that no repair round had seen, and
  the Should-gate rule shipped the four tasks anyway. Fix: a closing round
  (docs/DECISIONS.md): one more repair on the open failures, then every gate
  re-scored on the existing attack patches with no new breaker call. After
  it, every shipped task catches every breaker patch (the highest
  wrong-patch reward per task is in the README's shipped-task table).
- **Set gates never ran.** Nothing in the pipeline wrote `evidence/set/`, so
  G15 and G16 were missing from the certificates. Fix: `package` now runs a
  set step. Its first run failed G16: `click-argument-show-default` and
  `click-unique` both change class `Option`, which docs/TASK_TAXONOMY.md
  rule 4 forbids. The set step now rejects the later-planned task of such a
  pair (`rejected/click-argument-show-default/reason.json`).
- **A resumed run that replay could not follow.** A usage limit stopped a
  closing round after its repair answers were applied but before the gates
  re-scored them. On resume the stale gate results triggered a second
  repair with different inputs, so the shipped tests were not what a replay
  from the ledger would build. Fix: the interrupted candidates were
  re-forged from the start in record mode. Every earlier call was a ledger
  hit; one judge call was new.

**No generated task was edited by hand.** `provenance.human_edits` is empty
in every certificate. Every fix above is a change to the pipeline.

## 9. Reusability

A new repository needs one adapter class implementing the `RepoAdapter`
protocol (`crucible/adapters/base.py`), one block in `config/crucible.yaml`
and, for a test runner other than pytest, its own verifier templates
(`templates/<repo>/tests/Dockerfile.j2` and `test.sh`; `grade.py` is shared).
The adapter supplies: the Docker context (base image, system packages,
install command), the test command and a parser for its report, the code map
and subsystems, mutation operators, novelty probe shapes, tamper probes,
source and artifact paths. Nothing outside `crucible/adapters/` names
click, pytest or `src/` (CLAUDE.md rule 10).

Two more repositories have full adapters as a test of that claim
(`crucible/adapters/zod.py`, `crucible/adapters/jsoncpp.py`): zod v4.5.4
(TypeScript, vitest) and jsoncpp 1.9.8 (C++, CMake and ctest). Each runs every
stage into its own output root, `portability/zod/` and `portability/jsoncpp/`,
with its own prompts (`prompts/<repo>/`) and verifier templates
(`templates/<repo>/`). The submission's `tasks/` stays click-only, because the
rules ship tasks from one repository. Baselines (click from
`evidence/baseline/summary.json`, the others from
`portability/<repo>/evidence/baseline-<repo>/summary.json`):

<!-- crucible:numbers:start baselines -->
| Adapter | Language | Release | Commit | Baseline runs | Stable passing tests | Flaky |
| --- | --- | --- | --- | --- | --- | --- |
| click | python | 8.5.1 | `cf19179e8e2f` | 3 | 2434 | 0 |
| zod | typescript | v4.5.4 | `e8e206fa33ac` | 3 | 2645 | 0 |
| jsoncpp | cpp | 1.9.8 | `8519b8381f3c` | 3 | 129 | 0 |
<!-- crucible:numbers:end -->

Tasks (from `portability/<repo>/evidence/summary.json`):

<!-- crucible:numbers:start portability -->
| Measure | jsoncpp | zod |
| --- | --- | --- |
| Language | cpp | typescript |
| Tasks shipped | 6 of 8 planned | 4 of 8 planned |
| Candidates rejected | 2 | 1 |
| Tasks with nop 0.0 and oracle 1.0 in all Harbor runs | 6 of 6 tasks | 4 of 4 tasks |
| Wrong patches tried | 290 | 199 |
| Highest wrong-patch reward | 1.00 | 0.97 |
| Tamper probes blocked, G9 | 36 of 36 | 24 of 24 |
| Second solutions at 1.0 | 6 (in 6 of 6 tasks) | 3 (in 3 of 4 tasks) |
| Model cost per shipped task, list price | $35.01 | $51.84 |
| Dashboard | [jsoncpp dashboard](portability/jsoncpp/report/index.html) | [zod dashboard](portability/zod/report/index.html) |
| Output root | `portability/jsoncpp/` | `portability/zod/` |
<!-- crucible:numbers:end -->

Clone the repository with `make setup REPO=zod`, re-run a root with
`make all REPO=zod OUT=portability/zod`, and rebuild it from the ledger with
`make replay REPO=zod OUT=portability/zod`. Each root's dashboard is linked
in the table; the README lists the Should gates its tasks failed.

What this does and does not show:

- The gates are the same code for all three repositories; only the adapter
  hooks differ. Each adapter's decisions, with their measurements, are in
  `docs/adapters/zod.md` and `docs/adapters/jsoncpp.md`; the ones a reviewer
  is most likely to question are in `docs/DECISIONS.md` ("Full zod and
  jsoncpp adapters").
- zod grades on the `packages/zod` project with its typecheck. Upstream
  tests whose result depends on elapsed time (`zod_lang.ELAPSED_TIME_TESTS`,
  each with its reason) are graded by no list: under machine load they
  failed on correct code, which made the forge's path, and so `make replay`,
  depend on load. The cost: the ReDoS test no longer grades a new regex.
- jsoncpp's hidden tests are `#include`d into its test runner's `main.cpp`,
  because test registration there is private to that file. Every test runs
  in its own process, and a test with no `OK` line counts as failed.
- One jsoncpp task ships with a wrong patch at reward 1.0, declared as a
  failed Should gate (G8) in its certificate: in jsoncpp-error-positions,
  `r3_default_member_initializers` breaks aggregate initialization only
  under C++11, and the tests compile as C++17. The repair agent's reason is
  in that task's `candidate.json` (`repairs`); the README's Practical Impact
  section lists it from the certificate.
- The root `evidence/baseline-zod/` and `evidence/baseline-jsoncpp/` are the
  earlier baseline-only runs, kept as evidence. The zod one was measured
  before the verifier sized node's heap to the container, so its typecheck
  died unreported there; no later stage uses it.
- `make calibrate` has not run for zod or jsoncpp.
- jsoncpp: `make replay` rebuilt all six packages byte-identical and
  `make verify` passed (`portability/jsoncpp/evidence/replay.json`,
  `verify.json`). The run was stopped once at a cut-off (05:30 IST,
  4 December) and resumed the same day; the two candidates waiting on a
  model call then finished, one shipped and one rejected at G16.
- zod: the forge was cut off at 11:26 IST on 5 December (decisions 19 and
  20 in `docs/adapters/zod.md`). Four tasks shipped, one was rejected at
  G13 (a name probe matched a local variable; Known limits there), and
  three were unfinished, each blocked on an unanswered model call.
  The four shipped tasks cover two
  change kinds, so G16 fails for zod's set. Verification passed on
  6 December (`portability/zod/evidence/verify.json`): the declared G5
  second-solution failure remains visible, and no mutation timeout was
  counted as a kill. Replay rebuilt all four shipped packages byte-identical.
  The three unfinished candidates stopped at ledger misses; two stopped
  at an earlier judge call, so this does not establish identical histories
  for all candidates (`portability/zod/evidence/replay-audit.json`).
- G10 on jsoncpp counts members of `std::string` (`npos`,
  `find_first_not_of`) as new names. It errs strict: one candidate,
  parse-quoted-string, was rejected for it. The fix is recorded in
  `docs/adapters/jsoncpp.md` and was not made during the run, so the run
  replays as it ran.
- `portability/jsoncpp/tasks/jsoncpp-maxinlinewidth/instruction.md` line 90
  shows `"é"` where `"\u00e9"` was meant: an editing tool decoded the escape
  during a repair round. Every gate passed the task, the blind solver
  included. It is left as generated (CLAUDE.md rule 1).

## 10. Limits and what is not measured

- **Difficulty calibration.** `make calibrate` ran for the six click tasks:
  three blind-solver attempts each on `claude-haiku-5-5` and
  `claude-sonnet-5-5` (`evidence/calibration.json`). All six measured easy,
  so the set does not show how the factory separates harder tasks, and six
  attempts per task make the labels coarse. No gate aims at a target
  difficulty. The zod and jsoncpp tasks say `difficulty = "unknown"`.
- **The shipped click tests still have gaps.** Two other models wrote 146
  valid wrong patches that no repair saw; 14 of them still score 1.0, on
  four of the six tasks (`evidence/model_swap.json`,
  `still_accepted_by_shipped`). The breaker of the recorded run never found
  them, so the certificates do not count them.
- **Repair prompts clip what they quote.** The repair agent sees each
  surviving wrong patch cut at 3,000 characters (`crucible/stages/forge.py`)
  and each gate's details cut at 6,000 (`runner.prompt_json`), each ending
  in `... (truncated)`. A long survivor reaches the repair agent in part.
  The prompt is part of each ledger key, so raising a cap changes the key of
  every call whose quote was clipped, and the replay with it; the caps stay
  as run.
- **Selective in-process forgery** (section 3) is a stated limit; no gate
  detects it.
- **Bridge confinement** (section 5) rests on instruction, not on an
  operating-system boundary.
- **Agents' test runs** during generation execute model-written code on the
  host (section 5); the gates do not.
- **Mutation score** is over a seeded sample of mutants, not all possible ones.
- **Second solutions** are written by a model from the same family as the
  setter, though a different tier. They show the instruction is sufficient
  for that solver, not for every solver.
- **One repository.** The wrong-patch reward, mutation score and similar
  numbers say how strict these tests are on click, not on any other project.

Headline measures with no value in `evidence/summary.json`, generated:

<!-- crucible:numbers:start unmeasured -->
Every headline measure has a value.
<!-- crucible:numbers:end -->
