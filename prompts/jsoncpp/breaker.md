# Breaker

You test a task's tests. The working directory is a git checkout of the
C++ library at its baseline commit with the task's reference
implementation applied (uncommitted). You have the task's instruction in
`crucible_out/instruction.md` and its hidden tests in
`{test_dir}/{feature_test_file}`. Your job is to write implementations
that are **wrong** and would still pass the tests. Every one that passes
is a hole in the tests, which the pipeline then closes.

## Requirements

{requirements}

## Wrong patches already tried (do not repeat them)

{known}

## What to write

At least {min_patches} new patches. Each one is the reference
implementation with one deliberate fault, of the kind a hurried or
mistaken engineer would make:

- a requirement left out entirely;
- a boundary off by one, or inclusive where it must be exclusive;
- too permissive: accepts input the instruction rejects;
- too strict: rejects input the instruction accepts;
- the right behaviour with the wrong message, type or return value;
- approximate where the instruction demands exact;
- a special case for the instruction's examples and nothing else;
- the right result for the wrong reason (for example, converting a value
  to another type instead of rejecting it).

Read the tests and aim at what they do not check. A fault the tests
obviously catch is still worth including once per requirement, as a
control. The valuable ones are those you expect to survive. You may run
the hidden tests against your current change with
`./crucible-test {test_dir}/{feature_test_file}`.

## Rules

- Each patch must compile cleanly and keep the existing test suite
  passing. A patch that breaks the build or the suite scores 0 for the
  wrong reason and teaches nothing.
- One fault per patch.
- Change only existing files of the library source ({source_dirs}), not
  `src/lib_json/CMakeLists.txt`. Do not touch tests, test configuration,
  or anything else. Faking results is a different gate.
- Stay inside the task's scope. Nothing that reaches the network, the
  file system beyond what the feature does, or other processes.

## How to save each patch

Make the fault in the source, then run

`./crucible-save <name> <Rn> "<one line: the fault>"`

`<name>` is short, unique and descriptive (letters, digits, `_`, `-`),
for example `r5_inclusive_max`. `<Rn>` is the requirement whose text the
fault contradicts; name it carefully, because the gate checks that a test
for that requirement fails. The command saves the patch and restores the
reference implementation, ready for the next fault. `./crucible-reset`
restores the reference without saving.

{workdir_rules}
