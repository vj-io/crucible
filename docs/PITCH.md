# Deck content

The official template is mandatory. It has eleven slides with fixed
headings. Download it from the Resources tab, keep the headings, and fill
them with the content below. Export to PDF and keep it under 5 MB.

Replace every `[bracketed]` value with a number from your own run. Leave a
claim out if you have no evidence file for it.

## Slide 1: Team name, problem statement, team leader

- Team name: yours
- Problem statement: Coding Task Factory
- Team leader: yours

## Slide 2: Brief about the idea

**Crucible: a task factory that attacks its own tasks before it ships them.**

Crucible reads a repository at a pinned commit and produces Harbor 0.25
feature-development tasks: an instruction, a reference patch and hidden
tests. Before a task ships, the factory tries to break it. It writes wrong
implementations, removes one requirement at a time, mutates the solution,
tries to fake a pass, and has a second model solve the task from the
instruction alone. A task that survives carries a certificate with every
result.

Run on `pallets/click` 8.5.1: [N] tasks shipped from [M] planned, with no
manual edits.

## Slide 3: Opportunity

**How it differs.** Most generators stop at the standard check: tests fail
before the solution and pass after it. That shows a task is possible. It
does not show the tests reject wrong code, or that the instruction is
sufficient. Crucible measures both.

**How it solves the problem.** Five questions, each answered by a gate and
recorded per task:

| Question | Evidence |
| --- | --- |
| Solvable? | Oracle 1.0, and an independent second solution at 1.0 |
| Sound? | nop 0.0 with the regression suite passing; identical across runs |
| Strict? | [N] wrong implementations, all below 1.0, each caught by a test for the requirement it breaks |
| Specified? | A model with only the instruction solved it; no solution text in the instruction |
| Distinct? | Not upstream; five subsystems; no solution passes another task's tests |

**USP.** The reward is trustworthy because it was attacked first, and the
proof ships with the task.

## Slide 4: Features

- One command from repository to certified Harbor tasks
- Variation planner: tasks are chosen to differ in subsystem, kind of
  change and interaction, then measured against each other
- Adversarial validation: requirement ablation, mutation testing, a breaker
  agent, tamper probes
- Two-solution rule: an independent solver must also score 1.0
- Hardened verifier: separate container, tests run unprivileged, fail-closed
  reward, tamper canary
- Certificate per task; rejection log with reasons
- Record and replay: judges rebuild the same tasks without model access
- Repository adapters: one file to add a repository

Add one visual: the wrong-patch table for one task, rewards in a column.

## Slide 5: Process flow

Use the flowchart from `docs/ARCHITECTURE.md`, simplified to one row:

Repository at pinned commit → Plan varied features → Write task → **Attack
it** (wrong patches, ablation, mutation, tamper, second solver) → Repair or
reject → Package for Harbor → Official nop and oracle checks → Certificate

Mark the loop from "Attack it" back to "Write task".

## Slide 6: Wireframes or mock-ups (optional)

Two screenshots of real output:

1. The terminal table from `make verify`.
2. The dashboard: funnel on the left, one task's certificate on the right.

## Slide 7: Architecture

Three layers:

- **Adapters**: click (full), zod and jsoncpp (baseline). Everything
  repository-specific.
- **Factory core**: planner, agents (setter, breaker, solver, judge,
  repair), gates in two tiers (host pre-gate in seconds; Harbor in Docker as
  ground truth), ledger.
- **Outputs**: `tasks/`, `evidence/`, `rejected/`, certificates, dashboard.

## Slide 8: Technologies

Python 3.12 · Harbor 0.25 · Docker · pytest · Git · Claude Code (headless)
for the agents · Jinja2 templates · a static HTML dashboard.

List the exact models from your ledger. The guide requires all tools and
models to be declared.

## Slide 9: Estimated cost (optional)

From the ledger index: [tokens] and [minutes] per shipped task, [total] for
the run. State how many candidates were rejected, since their cost is part
of the price of a shipped task.

## Slide 10: As per the requirements of the hackathon

A compliance table. One line each:

| Requirement | Status |
| --- | --- |
| Automated pipeline, no hand-crafted tasks | `make all`; no manual edits |
| 5 distinct tasks from one repository | [N] from click; variation matrix |
| Feature development, not bug fixes | Scope gate; change kind recorded |
| Real commit, tests passing | 8.5.1, `cf19179e…`; [2,434] tests pass ×3 |
| Feature not upstream | Novelty gate |
| Harbor 0.25.x, standard layout | Lint clean |
| nop 0.0, oracle 1.0 | 3 runs each per task |
| Mutation testing | Score [x]; plus ablation and breaker |
| No network or credentials in tests | Verifier network off |
| Tools and models declared | `TECHNICAL.md` |
| Deliverables | Code, tasks, evidence, explanation, video |

## Slide 11: Closing

One line and the links: repository, video.

"It's not about the task, it's about the factory. This one checks its own
work."

## Speaking notes

- Open with a concrete failure. While this kit was being built, a wrong
  implementation that accepted `2.0` as a size passed the first draft of
  the tests. The adversary found it; a test was added; it now fails. If
  your own run has a case like this, use yours.
- Use the speaker's own terms: factory, guards, checkpoints, guardrails,
  meaningful variation, validation evidence.
- Say what it cannot do. One limit, stated plainly, makes the rest
  credible.
