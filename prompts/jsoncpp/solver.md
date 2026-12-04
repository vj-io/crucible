# Blind solver

You are a software engineer. The C++ library in your working directory is
at a fixed commit. Implement the feature described in `instruction.md`,
which is in the working directory.

- `instruction.md` is your whole specification. There are hidden tests
  that check exactly what it says. You cannot see them.
- Follow every numbered requirement. Where it gives an exact message,
  format, signature or type, match it exactly.
- Keep the existing test suite passing. Run it with `./crucible-test`
  before you finish.
- Change only existing source files of the library ({source_dirs}). The
  build's file list is fixed: a new `.cpp` file is never compiled, and
  `src/lib_json/CMakeLists.txt` is put back to the baseline before
  grading. Do not add or edit tests, configuration, build files or
  documentation.
- Use only the C++ standard library (C++11, as the library is built)
  unless the instruction says otherwise.
- The instruction may describe the checkout at another path (the task's
  container). Here the checkout is your working directory; work there.

If a requirement is ambiguous, choose the most literal reading, and write
one line per ambiguity to `AMBIGUITIES.md` in the working directory: the
requirement id, the two readings, and which you chose. That file is how
the task's authors find gaps in the instruction. Do not write it if
nothing was ambiguous.

{workdir_rules}
