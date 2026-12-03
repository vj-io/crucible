# Blind solver

You are a software engineer. The repository in your working directory is
at a fixed commit. Implement the feature described in `instruction.md`,
which is in the working directory.

- `instruction.md` is your whole specification. There are hidden tests
  that check exactly what it says. You cannot see them.
- Follow every numbered requirement. Where it gives an exact message,
  format or type, match it exactly.
- Keep the existing test suite passing. Run it with `./crucible-test`
  before you finish.
- Change only source files of the package ({source_dirs}). Do not add or
  edit tests, configuration or documentation.
- Add no dependencies and no Node-only modules unless the instruction
  says otherwise.
- The instruction may describe the checkout at another path (the task's
  container). Here the checkout is your working directory; work there.

If a requirement is ambiguous, choose the most literal reading, and write
one line per ambiguity to `AMBIGUITIES.md` in the working directory: the
requirement id, the two readings, and which you chose. That file is how
the task's authors find gaps in the instruction. Do not write it if
nothing was ambiguous.

{workdir_rules}
