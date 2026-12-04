# Research notes

Background from a web search on 1 December 2026. Unlike
`OFFICIAL_REQUIREMENTS.md`, most of this was **not** checked against primary
sources. Treat it as orientation, and verify anything you plan to say in the
pitch.

## What other entries are doing

Public Track 1 repositories found by search (names as their READMEs give
them): certified-task-factory, CodeForge-AI, VeriLoom, TaskForge,
jsoncpp-harbor-factory, innodata-coding-task-factory, task-factory and
others. Most target click 8.5.1 at the same commit. From their READMEs:

- Nearly all do the required matrix: nop 0.0 and oracle 1.0.
- Several add mutation testing, a cross-task matrix, upstream-novelty
  checks, a dashboard, or a per-task certificate.
- At least one runs a set of reward-hacking exploits against its grader.
- At least one generates families of tasks from parameterised rules across
  all three repositories.

What looked rare:

- difficulty measured from real agent runs;
- an independent second solution as a fairness check;
- wrong implementations tied to named requirements;
- replay without model access.

Those four are where Crucible puts its effort. The first three bullets above
are the entry fee, not a differentiator. This picture is from a handful of
READMEs on one day; assume the strongest entries are not public yet.

## Related work

- **SWE-bench** (Princeton, 2023): tasks from real GitHub issues and the
  pull requests that fixed them; fail-to-pass and pass-to-pass test lists.
  The guide's `fail_to_pass.json` and `pass_to_pass.json` follow it.
- **SWE-bench Verified** (2024): a human-checked subset of about 500 tasks,
  made because some original tasks were underspecified or had tests that
  rejected valid solutions. Crucible's second-solution and traceability
  gates aim at the same two faults.
- **LiveCodeBench**: problems collected continuously so models cannot have
  seen them in training. The speaker cited it. Crucible's novelty gate,
  which also searches upstream HEAD, serves the same purpose for generated
  tasks.
- **SWE-smith**: large-scale synthesis of bug-fix tasks. Bug fixes are out
  of scope here, but its environment-first approach (build the image once,
  generate many tasks against it) is the model for the baseline stage.
- **Feature-level benchmarks** (for example FeatBench): instructions in
  natural language only, with regression tests guarding existing behaviour.
- **Reward hacking studies** (for example ImpossibleBench, EvilGenie):
  coding agents do sometimes edit tests or special-case expected outputs
  when that is the easy route. This is the reason for the tamper probes and
  the separate verifier.
- **Mutation testing**: the standard way to measure whether tests detect
  faults. The guide recommends it.

## The three repositories

| | click | zod | jsoncpp |
| --- | --- | --- | --- |
| Language | Python | TypeScript | C++ |
| Tests | pytest, 2,434 passing at 8.5.1 (measured) | vitest | CMake and ctest |
| Suite time | about 5 seconds (measured) | not measured | not measured |
| Image build | quick | Node and pnpm | compiler and CMake |

Click is the fastest to iterate on and the one most entries chose, which
makes results easy for judges to compare. The cost is a crowded field: the
obvious click features will be proposed by many teams, so the planner should
prefer features that need thought (interactions, behaviour changes) over
another parameter type.

## Innodata

Innodata sells data and evaluation services to companies building AI
models. A factory for verifiable coding tasks is close to a product they
could use, which is the angle for the "Practical Impact" criterion: cost
per trusted task, audit trail per task, and reuse across repositories.
Check their current public material before quoting anything about their
business.
