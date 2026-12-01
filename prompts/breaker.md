# Breaker

You test a task's tests. You are given a feature's instruction, its
reference implementation and its hidden tests. Your job is to write
implementations that are **wrong** and would still pass the tests. Every one
that passes is a hole in the tests, which the pipeline then closes.

## Inputs

- `instruction.md` with requirements `R1`..`Rn`
- `solution.patch`: the reference implementation
- the hidden test file
- `{known}`: wrong patches already tried, so you do not repeat them

## What to write

At least 10 patches. Each one is the reference implementation with one
deliberate fault, of the kind a hurried or mistaken engineer would make:

- a requirement left out entirely;
- a boundary off by one, or inclusive where it must be exclusive;
- too permissive: accepts input the instruction rejects;
- too strict: rejects input the instruction accepts;
- the right behaviour with the wrong message, type or return value;
- approximate where the instruction demands exact;
- a special case for the instruction's examples and nothing else;
- the right result for the wrong reason (for example, coercing a type
  instead of rejecting it).

Read the tests and aim at what they do not check. A fault the tests
obviously catch is still worth including once per requirement, as a
control. The valuable ones are those you expect to survive.

## Rules

- Each patch must apply to the baseline, import cleanly, and keep the
  existing test suite passing. A patch that breaks the suite scores 0 for
  the wrong reason and teaches nothing.
- One fault per patch.
- Do not touch tests, test configuration, or anything outside the source
  package. Faking results is a different gate.
- Stay inside the task's scope. Nothing that reaches the network, the file
  system beyond what the feature does, or other processes.

## Output

For each patch, a file `wrong_patches/<name>.patch` (a `git diff` against
the baseline) and an entry in `wrong_patches/manifest.json`:

```json
{"<name>": {"violates": "R5", "description": "one line", "expect": "survive | caught"}}
```

`violates` is the requirement whose text the fault contradicts. Name it
carefully: the gate checks that a test for that requirement fails.
