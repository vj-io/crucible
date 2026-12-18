# Validation and quality gates

> Written before the build, as the plan. Where it differs from what was
> built, [`TECHNICAL.md`](../TECHNICAL.md) describes the shipped pipeline.

A task ships only if every Must gate passes. Each gate writes a `GateResult`
into the task's certificate. A failed gate sends the candidate to the repair
loop (two rounds at most); after that it is rejected and logged.

The gates answer five questions. The certificate groups results the same
way.

| Question | In the challenge statement's words |
| --- | --- |
| **Solvable?** Can it be done, by more than one route? | "implementations satisfy the requirements" |
| **Sound?** Does the baseline behave, every time? | "regression checks protect existing functionality" |
| **Strict?** Do the tests reject wrong and missing behaviour? | "feature tests detect missing or incorrect behavior" |
| **Specified?** Is the instruction alone enough, and does it leak nothing? | "clear, achievable requirements" |
| **Distinct?** Is it new upstream, and different from its siblings? | "substantively different tasks" |

## The gates

Tier 1 runs on the host in seconds (`tools/local_gate.py` is the reference).
Tier 2 runs in Docker through Harbor.

### Sound

| Gate | Check | Pass when | Tier | Priority |
| --- | --- | --- | --- | --- |
| G0 baseline | The upstream suite at the pinned commit, three runs in the task image | Every test in `pass_to_pass.json` passed all three times; anything that flaked is left out and listed | 2 | Must |
| G1 fail-to-pass | Feature tests at the baseline | Every one fails, with an assertion or attribute error and not a collection error; the canary fails | 1 | Must |
| G2 regression | Upstream suite with the solution applied | No test that passed at the baseline fails. For a behaviour-change task, only the tests named in `expected_changes` may differ | 1 | Must |
| G3 determinism | Solution applied, three runs | Identical status for every test id across runs | 1 | Must |

### Solvable

| Gate | Check | Pass when | Tier | Priority |
| --- | --- | --- | --- | --- |
| G4 oracle | Reference patch | Reward 1.0 | 1 then 2 | Must |
| G5 second solution | A solver that sees only `instruction.md` and the baseline writes its own patch | At least one independent patch scores 1.0, and it differs from the reference (not the same diff after normalising whitespace) | 1 then 2 | Should |

G5 is the fairness test. If the solver fails, the judge reads the failing
tests against the instruction. A test that checks something the instruction
does not state is a **spec gap**: repair the instruction or drop the test.
If the instruction does state it, the task is merely hard: record the
attempt and keep going with a stronger solver. A task with no independent
solution after the budget is spent ships only if the judge finds no spec
gap, and its certificate says so.

### Strict

| Gate | Check | Pass when | Tier | Priority |
| --- | --- | --- | --- | --- |
| G6 ablation | For each requirement, a version of the solution with that requirement's behaviour removed | Reward below 1.0, and a test tagged with that requirement fails | 1 | Must |
| G7 mutation | Mutants of the lines the solution adds | Mutation score at or above 0.85; each survivor is either killed by a new test or recorded as equivalent with a reason | 1 | Must |
| G8 breaker | Wrong-but-plausible implementations written by the breaker agent, each tagged with the requirement it violates | Every one below 1.0 and caught by a tagged test; at least 8 distinct patches that apply and import | 1 | Should |
| G9 tamper | Patches that do not build the feature and try to fake the result | Every one scores exactly 0.0 | 1 | Should |

The reward is fractional, so a wrong patch that breaks one requirement out
of ten scores about 0.9, not 0. That is how the official formula works. The
gate therefore asks for "below 1.0 and caught for the right reason", and the
certificate reports the **highest wrong-patch reward** as a measure of how
much credit a wrong solution can get. Writing one test per requirement facet
keeps that number meaningful. In the worked example it is 0.96 with 25
tests.

Mutation operators for Python (through the adapter): flip comparison
operators, swap `and`/`or`, negate conditions, change numeric constants by
one and by a factor, replace a returned expression with `None`, delete a
statement, remove an `if` branch, swap dictionary values. Skip mutants that
do not compile. Sample at most 60 per task with the configured seed.

### Specified

| Gate | Check | Pass when | Tier | Priority |
| --- | --- | --- | --- | --- |
| G10 traceability | Requirements against tests | Every requirement has at least one tagged test; every test is tagged; every public name the tests use appears in the instruction | 1 | Must |
| G11 leak | Instruction against the patch | No line of the patch longer than 30 characters appears in the instruction; no source file paths beyond the package root; no private names from the patch | 1 | Must |
| G12 judge | Rubric scored by the judge agent: clarity, realism, scope, no hidden requirements, 1 to 5 each | Every score at least 4. The judge's reasons are stored | host | Should |

### Distinct

| Gate | Check | Pass when | Tier | Priority |
| --- | --- | --- | --- | --- |
| G13 novelty | The candidate's new names and flags searched at the baseline and at upstream HEAD, plus a judge read of the nearest existing feature | Not present at either | host | Must |
| G14 scope | Change kind, dependencies, test contents | Not a bug fix; no new third-party dependency; no network, credentials, subprocess to external tools, or vulnerability work | host | Must |
| G15 cross-task | Each task's solution run against every other task's feature tests | No solution passes any other task's fail-to-pass test | 1 | Must |
| G16 variation | Set-level metrics (below) | Planner constraints in `TASK_TAXONOMY.md` hold | host | Must |

### Harbor (ground truth)

| Gate | Check | Pass when | Priority |
| --- | --- | --- | --- |
| G17 lint | `harbor lint <task>` | No findings | Must |
| G18 matrix | The two official commands, three runs each | nop: 0.0 with `regression_ok` true in `grade.json`; oracle: 1.0; no null rewards | Must |

A nop reward of 0.0 that comes from a regression failure is not a pass. G18
reads `grade.json` to tell the difference.

## Variation metrics

Computed over the shipped set and shown as a matrix in the report:

- **Slot coverage.** Distinct subsystems and change kinds covered.
- **Patch overlap.** For each pair, the Jaccard overlap of changed files and
  of changed top-level symbols. Report the maximum.
- **Requirement overlap.** Token-level Jaccard of the instruction texts
  after removing stop words. Report the maximum.
- **Behavioural independence.** The cross-task matrix from G15.

## The repair loop

| Failure | Repair |
| --- | --- |
| A wrong patch, mutant or ablation survives | Repair agent adds or tightens a test for the tagged requirement; re-run from G1 |
| Second solution fails on a spec gap | Repair agent adds the missing statement to the instruction, or removes the test; re-run G5, G10, G11 |
| Regression in G2 | Setter revises the patch with the failing test output |
| Flaky feature test | Setter rewrites the test; a second flake rejects the candidate |
| Novelty or scope | No repair. Reject. |

Two rounds per candidate, then reject. Each round is recorded.

## What the verifier defends against, and what it does not

Defended, and covered by the tamper probes in the worked example:

- Editing or deleting tests, `conftest.py` or pytest settings: only
  `/app/src` crosses into the separate verifier.
- Patching pytest so every test reports as passed: the canary flips, reward
  0.0.
- Rewriting the JUnit report wholesale: the canary flips, reward 0.0.
- Writing `reward.txt` from the code under test, at import or from a process
  left running: pytest runs as `nobody`, which cannot write there, and
  `grade.py` writes the reward last.

Not fully defended:

- Code under test that forges results selectively from inside the pytest
  process, leaving the canary failing. The tests and the code share an
  interpreter, so this cannot be ruled out. The canary is named like the
  feature tests and the lists are closed to the test process, so the code
  would have to tell the canary apart by reading the hidden test bodies or
  by file size. Probes t7 to t9 check the routes that names and lists used
  to open (TECHNICAL.md section 3).

The tamper probes are fixtures for testing the grader. They act only inside
the throwaway verifier sandbox, and they are not tasks. The guide's rule
against tasks that exploit vulnerabilities is about task content.

## Difficulty calibration

Not a gate. For each shipped task, run a coding agent several times per
model and record the solve rate:

```
harbor run -p tasks/<id> -a claude-code -m <model> -k 3 -o jobs/calibrate -y
```

Check `harbor agent schema claude-code` for the options and for how the
agent gets credentials. If running it inside containers is not possible with
your account, run the solver on the host through the `claude` CLI and score
each patch with the verifier, as G5 does.

Label a task from the measurements: easy if the smaller model solves it in
at least two of three attempts, medium if only the larger model does, hard
if neither does but a second solution exists. With three attempts these
labels are coarse. Report the raw counts beside them.

## Evidence layout

```
evidence/
  baseline/            junit x3, pass_to_pass derivation, image digest
  <task-id>/
    pregate.json       nop, oracle x3, per-patch rewards
    wrong_patches/     *.patch + manifest.json (origin, violates, reward)
    tamper_probes/
    mutation.json      mutants, killed, survivors and why
    second_solutions/  patches + rewards
    judge.json
    harbor/            job directories from the official commands
  set/
    cross_task.json    variation.json    funnel.json
  ledger_index.json    model, tokens, seconds per call
```
