## How this run works

- Your working directory is a git checkout of the repository at its
  baseline commit (`HEAD`). Everything you need is inside it. Read, search
  and edit files only inside the working directory. Do not read, list or
  search any path outside it, even one you know or can guess.
- Commands you may run, from the working directory, and nothing else:
  - `./crucible-test [test files, Fixture/test names or file::Fixture/test ids]`
    builds the library and the test runner from this checkout in the
    task's Docker image and runs the test suite, or the tests you name
    (each test in its own process). Always use it instead of calling a
    compiler, CMake or a test runner yourself: there is no build toolchain
    outside that image. A run takes about half a minute to a few minutes,
    so name the tests you need. With no arguments it runs the whole
    existing suite. It prints the build output when the build fails, then
    one `PASS` or `FAIL` line per test with the failure details.
  - `./crucible-test --baseline <test files> [tests]` runs the named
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
