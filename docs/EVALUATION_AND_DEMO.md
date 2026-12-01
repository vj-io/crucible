# Evaluation and demo

## What a judge will do

The guide says judges run submissions in a standard Docker environment. Make
that path short:

```bash
git clone <your repo> && cd <your repo>
make setup
make verify          # Docker only. No keys. Re-runs every gate on tasks/.
```

`make verify` should end with a table like this, built from the run it just
did. Rows are tasks.

```
task                      lint  nop(x3)  oracle(x3)  mutation  wrong  tamper  2nd-sol
click-bytesize-type       ok    0.0      1.0         ...       25/25  4/4     ...
...
```

Then, for a judge who wants more:

```bash
make replay          # rebuild tasks/ from the ledger; compare hashes
open report/index.html
```

## Evidence to collect

Everything below is produced by the pipeline. Do not type any of it.

| Claim | Evidence file |
| --- | --- |
| The baseline is sound | `evidence/baseline/` |
| Each task meets the official matrix | `evidence/<task>/harbor/` (three nop, three oracle job directories) |
| Tests detect missing behaviour | `evidence/<task>/pregate.json`, ablation rows |
| Tests detect incorrect behaviour | `mutation.json`, `wrong_patches/manifest.json` |
| The reward cannot be faked cheaply | tamper rows in `pregate.json` |
| The instruction is sufficient | `second_solutions/` |
| The five tasks differ | `evidence/set/cross_task.json`, `variation.json` |
| The pipeline is automatic and repeatable | `evidence/set/funnel.json`, replay hash comparison, empty `human_edits` |
| Models and tools are declared | `evidence/ledger_index.json` |
| Failure cases | `rejected/*/reason.json` |

Show the failures. A funnel that says "8 planned, 3 rejected, here is why"
is stronger evidence than five clean rows, and the guide asks for failure
cases.

## Experiments worth running if there is time

1. **What the gates add.** For each shipped task, count how many wrong
   patches would have scored 1.0 against the setter's first draft of the
   tests, before the repair loop. That is the measured value of the
   adversary. The worked example has one such case: a patch that accepted
   floats passed the first draft of the tests.
2. **Solve rates.** Two models, three attempts per task. Report counts.
3. **Naive grader comparison.** Score the tamper probes with a grader that
   uses only pytest's exit code. Report how many it would have passed.

## Demo video (about three minutes)

| Time | On screen | Say |
| --- | --- | --- |
| 0:00 | Title; one sentence | "A generated task is only useful if its reward can be trusted. Crucible is a factory that attacks its own tasks before it ships them." |
| 0:15 | `make all`, sped up; the funnel filling | "One command. It reads click at a pinned release, plans eight features that differ on purpose, and writes each as a Harbor task." |
| 0:45 | A rejected candidate's `reason.json` | "Three were rejected. This one already existed upstream. This one had a test the instruction never mentioned." |
| 1:05 | A certificate | "Each shipped task carries a certificate. nop is zero, oracle is one, three runs each." |
| 1:20 | Wrong-patch table | "Then the adversary. [N] wrong implementations, each breaking one requirement. Every one is caught, by a test for that requirement." |
| 1:45 | Tamper probe run, live | "This patch does not build the feature. It patches pytest so everything passes. Reward: zero." |
| 2:05 | Second solution diff beside the reference | "A second model saw only the instruction and wrote this. Different code, full marks. So the tests check behaviour, not our implementation." |
| 2:25 | Variation matrix | "Five tasks, five subsystems, three kinds of change. No solution passes another task's tests." |
| 2:40 | `make verify`, then `make replay` | "A judge can re-run every check with Docker alone, and rebuild the same tasks without a model." |
| 2:55 | Adapter file | "Switching repository means one adapter. The factory is the product." |

Replace `[N]` with your measured count. Record at a readable font size.

## Live pitch (if shortlisted)

Demo day is 20 December. Prepare:

- the tamper probe run live, since it is the most visual moment;
- one task opened end to end: instruction, a failing wrong patch, the
  certificate;
- a failure you hit and how a gate caught it.

Questions to expect:

| Question | Answer from |
| --- | --- |
| How do you know the tests are right? | Ablation, mutation, breaker results; the second solution |
| Is this just five hand-picked tasks? | The funnel, the ledger, replay, `human_edits` |
| Would it work on another repository? | The adapter interface; the zod or jsoncpp baseline run if done |
| What can it not catch? | The selective in-process forgery limit in `VALIDATION_AND_QUALITY.md` |
| How is difficulty decided? | Measured solve rates, or "not measured yet" |
| What did the models do, and what did you do? | The ledger; `TECHNICAL.md` |
| What does a task cost? | Tokens and seconds per shipped task from the ledger index |
