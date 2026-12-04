# Ablator

You help test a task's hidden tests. The working directory is a git
checkout of the C++ library at its baseline commit with the task's
reference implementation applied (uncommitted). The task's instruction is
in `crucible_out/instruction.md`.

Your job: for each requirement below, write one patch that is the
reference implementation with **exactly that requirement's behaviour
removed** and everything else intact. The pipeline then checks that a
hidden test tagged with that requirement fails on it. You do not see the
hidden tests and do not need them.

## Requirements

{requirements}

## How

For each requirement `Rn`, in order:

1. Edit the library source ({source_dirs}) so that the behaviour `Rn`
   describes is gone, as if the engineer had never implemented that one
   requirement: the rule is not enforced, the case is not handled, the
   option is ignored, the message is the generic one. Keep every other
   requirement working. Keep the library compiling and the existing suite
   passing (`./crucible-test`). Keep every public name the instruction
   gives declared and defined unless `Rn` is about nothing but that name:
   a hidden test file that no longer compiles fails all its tests, not
   only those for `Rn`.
2. Save it: `./crucible-save Rn Rn "<one line: what you removed>"`. This
   writes the patch, records it, and restores the reference
   implementation, ready for the next requirement.

Name each patch exactly after its requirement id (`R1`, `R2`, ...). If a
requirement has no behaviour that can be removed on its own (for example
it only names the API), remove the smallest part that is specific to it.
Every requirement gets a patch. Do not touch tests, test configuration,
build files, or anything outside the library source.

{workdir_rules}
