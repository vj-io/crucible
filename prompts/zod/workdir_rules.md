## How this run works

- Your working directory is a git checkout of the repository at its
  baseline commit (`HEAD`). Everything you need is inside it. Read, search
  and edit files only inside the working directory. Do not read, list or
  search any path outside it, even one you know or can guess.
- Commands you may run, from the working directory, and nothing else:
  - `./crucible-test [test paths and options]` runs the test suite, or the
    tests you name, against this checkout. Always use it instead of calling
    a test runner yourself: it runs vitest, with its typecheck, in the
    pinned image the task is graded in (this checkout has no node_modules).
    With no arguments it runs the whole existing suite (a few minutes); a
    named test file takes about half a minute. Name test files by their path
    from the working directory.
  - `./crucible-test --baseline <test files> [options]` runs the named
    test files against an untouched copy of the baseline commit, so you
    can see how they behave before any change.
  - `git diff`, `git status` and `ls`, to look at what you changed.
{helper_commands}
  Run commands one at a time: no pipes, no `cd`, no `&&`, no redirection.
  No package installs, no network, no other programs. Use your file tools
  to read and search.
- Do not commit, and do not change files you were not asked to change.
- When the work described above is done, stop. Your final message is one
  short line saying what you did; the pipeline reads the files you leave,
  not the message.
