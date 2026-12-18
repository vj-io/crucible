# Product requirements

> Written before the build, as the plan. Where it differs from what was
> built, [`TECHNICAL.md`](../TECHNICAL.md) describes the shipped pipeline.

## Problem

Teams that train and evaluate coding agents need a steady supply of tasks
whose reward can be trusted. Writing them by hand does not scale, and
generated tasks tend to fail in four ways:

1. **Weak tests.** The tests pass the reference solution and also pass
   wrong ones.
2. **Underspecified instructions.** The tests check behaviour the
   instruction never states, so a correct reading of the task still fails.
3. **Gameable rewards.** The agent can pass by editing tests or the runner
   instead of building the feature.
4. **Unknown difficulty and sameness.** Nobody measured how hard a task is,
   and five tasks turn out to be one task five times.

The usual check (fails before, passes after) catches none of these.

## Users

- **Data operations lead** at a company that supplies evaluation data. Needs
  volume, a predictable cost per task, and an audit trail for each one.
- **Benchmark builder.** Needs tasks that discriminate between models and
  come with measured difficulty.
- **Training team at a model lab.** Needs rewards an agent cannot game.
- **Hackathon judge.** Needs to run one command in Docker and see evidence.

## What Crucible does

Given a repository, a commit and a count, Crucible:

1. checks the baseline and builds a reusable image;
2. plans a set of features that differ from each other on purpose;
3. writes each feature's instruction, reference patch and hidden tests;
4. attacks each task with wrong implementations, requirement ablations,
   mutations and tamper probes, and strengthens the tests until none
   survive;
5. has a second solver, which sees only the instruction, produce an
   independent solution, and requires it to score 1.0;
6. packages the survivors for Harbor 0.25 and confirms them with the
   official `nop` and `oracle` commands;
7. writes a certificate per task, and a report for the set.

## User stories

- As a data operations lead, I run `crucible all --repo click --count 5` and
  get five certified task packages plus a log of every rejected candidate
  and the gate that rejected it.
- As a benchmark builder, I open a task's `certificate.json` and see which
  wrong implementations were tried and the reward each got.
- As a judge, I run `make verify` with Docker and no API keys, and every
  gate re-runs on the shipped tasks.
- As a judge, I run `make replay` and get the same task packages, byte for
  byte, without any model calls.
- As an engineer, I point the factory at a different repository by adding
  one adapter file and one config block.

## Functional requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| F1 | Pin and verify the baseline: tag and SHA agree, the suite passes three times inside the image, and tests that pass every time form the candidate regression list. | Must |
| F2 | Build a code map of the repository through the adapter: public API, modules, and which tests cover which module. | Must |
| F3 | Variation planner: choose candidates to cover the design space in `TASK_TAXONOMY.md`, not the first five ideas. | Must |
| F4 | Setter agent: for a planned slot, write numbered requirements, a reference patch and requirement-tagged tests. | Must |
| F5 | Novelty gate: reject a feature that exists at the baseline or upstream. | Must |
| F6 | Scope gate: reject bug fixes, network or credential use, vulnerability work, and new third-party dependencies. | Must |
| F7 | Derive `fail_to_pass.json` and `pass_to_pass.json` from repeated runs. | Must |
| F8 | Pre-gate without Docker: nop, oracle, determinism. | Must |
| F9 | Mutation testing of the lines the solution adds. | Must |
| F10 | Requirement ablation and breaker agent, with a test-strengthening loop. | Must |
| F11 | Tamper probes and a hardened verifier. | Should |
| F12 | Blind second solver and the two-solution rule. | Should |
| F13 | Judge agent: clarity, realism, scope, leak and interface checks. | Should |
| F14 | Package to Harbor 0.25 layout; `harbor lint`; official nop and oracle commands three times each. | Must |
| F15 | Set-level checks: cross-task matrix and variation metrics. | Must |
| F16 | Certificates, funnel, static dashboard. | Must |
| F17 | Ledger with record and replay. | Must |
| F18 | Difficulty calibration from agent solve rates. | Could |
| F19 | Adapters for zod and jsoncpp up to the baseline stage. | Could |
| F20 | Upstream drift audit: re-check novelty against upstream HEAD. | Could |

## Non-functional requirements

- **Repeatable.** Fixed seeds. Pinned image, Python packages and Harbor.
  `make replay` reproduces the packages exactly.
- **No manual steps.** One command from clean clone to tasks and report.
- **Fast feedback.** The pre-gate runs a full nop-plus-oracle check in under
  a minute without Docker, so most bad candidates never reach an image
  build.
- **Bounded cost.** A per-task budget for model calls and repair rounds.
  Exceeding it rejects the candidate.
- **Portable.** Linux and macOS with Docker. No GPU.
- **Honest.** Every reported number comes from a file in `evidence/`.
  Failures and rejected candidates are kept and shown.

## Compliance

| Official rule | How Crucible meets it |
| --- | --- |
| Automated pipeline, not hand-crafted tasks | `make all`; `provenance.human_edits` is empty and checked |
| Features or behaviour changes, not bug fixes | Scope gate; change kind recorded in `task.toml` |
| Start from a real commit with passing tests | Baseline stage; shallow fetch of the exact SHA in the Dockerfile |
| Five substantively different tasks | Variation planner and cross-task matrix |
| Exactly one repository | All shipped tasks come from click |
| 40-character `base_commit` in `task.toml` | Template field, checked at packaging |
| Feature must not exist upstream | Novelty gate at baseline and at upstream HEAD |
| Harbor 0.25.x | Pinned; schema taken from a real 0.25.0 install |
| `fail_to_pass.json` and `pass_to_pass.json` | Derived from repeated runs |
| nop gives 0.0, oracle gives 1.0 | Official commands, three runs each, logs kept |
| Mutation testing recommended | Mutation, ablation and breaker gates |
| No network or credentials in tests | Verifier runs with `network_mode = "no-network"`; scope gate |
| Declare tools and models | Ledger lists every model call; `TECHNICAL.md` summarises |
| Keys in environment variables | Never written to disk; checked by a secret scan before commit |

## Risks

| Risk | Mitigation |
| --- | --- |
| Separate-verifier hand-off does not work as read from the source | Day-1 check; fallback to shared mode with baseline tests restored from `/tests` |
| Docker builds are slow | One base image per repository; task images differ only in a small final layer |
| The model proposes features that exist upstream | Novelty gate before any implementation work |
| Tests are too tied to the reference implementation | Two-solution rule |
| Breaker finds nothing because it is weak | Ablation and mutation are deterministic and run regardless |
| Five days is short | Priorities above; ship Must first, and the worked example already passes |
| Model access inside Harbor containers needs an API key | Solver and breaker run on the host through the `claude` CLI; their patches are scored by the same verifier |

## Success measures

- Five or more tasks shipped with every Must gate passing.
- No wrong patch and no tamper probe scoring 1.0 on any shipped task.
- `make verify` and `make replay` succeed on a second machine.
