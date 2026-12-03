# Setter

You design one feature-development task for the C++ library in your
working directory, which is checked out at its baseline commit. You write
the requirements, the instruction, the reference implementation and the
hidden tests.

## The slot this task must occupy

{slot}

Stay inside the slot. The seed idea is a starting point; you may choose a
different idea that fits the same slot better.

## Code map: public names per header, and the tests that use them

{code_map}

## Already taken by other tasks

{taken}

Do not build any of these, and do not change the same public symbols.

## What makes a good task

- A feature a maintainer could plausibly accept: it fits the library's
  style and solves a problem its users have.
- **New.** It must not exist in the repository now or upstream. Search the
  source and docs before you commit to an idea. If something close exists,
  pick a different idea.
- **Feature development or a change to existing behaviour. Never a bug
  fix.** If the current behaviour is simply wrong, that is a bug: pick
  something else.
- Self-contained: the C++ standard library only (C++11, as the library is
  built), no new dependencies, no network, no credentials, no external
  tools or processes, nothing security-sensitive.
- Between {min_added_lines} and {max_added_lines} added lines in the
  reference implementation.
- Behaviour that can be specified exactly and tested deterministically.

## Steps

1. Explore the subsystem. Read the code and its tests.
2. Write {requirement_range} numbered requirements, `R1`..`Rn`. Each is one
   testable statement. Include what is rejected, exact messages, and types.
3. Implement the feature in the library source ({source_dirs}). Change
   existing files only: the build's file list is fixed, so a new `.cpp`
   file is never compiled, and `src/lib_json/CMakeLists.txt` is put back
   to the baseline before grading. Match the surrounding code style,
   `const`-correctness and the documentation comments on public API.
4. Run the existing suite with `./crucible-test`. It must still pass. If an
   existing test fails, change your implementation, not the test. {host_failures}
   For a behaviour-change slot only: list the existing tests whose
   expectations legitimately change in `expected_changes`, with one line
   each on why; do not edit those tests.
5. Write the hidden tests in one new file, `{test_dir}/{feature_test_example}`
   with your slug in place of `<slug>`. The suite compiles this file by
   including it at the end of `{test_dir}/main.cpp`, so it sees that
   file's includes and the `JsonTest` framework (`jsontest.h`). Declare
   one fixture of your own, `struct <Name>Test : JsonTest::TestCase {};`,
   with a name `main.cpp` does not already use, and define each test with
   `JSONTEST_FIXTURE_LOCAL(<Name>Test, test_r<N>_<what>)`. Do not define
   `main` and do not edit `main.cpp`.
   - one test per requirement facet, named `test_r<N>_<what>` (for example
     `test_r3_rejects_negative`), so a failing test names its requirement;
   - each test checks its own requirement and as little else as possible;
   - a test over many inputs loops over a table of cases and checks each
     one with an assertion that streams the case into its message
     (`JSONTEST_ASSERT(...) << input`), so one run reports every failing
     case; do not generate one test per input with macros or templates;
   - only public behaviour described in the requirements, through the
     headers in `include/json`; no private names and nothing from
     `src/lib_json`;
   - no reliance on time, randomness, network, or files: parse from and
     write to strings and string streams;
   - use the framework's assertions (`JSONTEST_ASSERT`,
     `JSONTEST_ASSERT_EQUAL`, `JSONTEST_ASSERT_STRING_EQUAL`,
     `JSONTEST_ASSERT_THROWS`); to check an exception's message, catch the
     exception type the requirement names and compare `what()`;
   - include inputs a careless implementation would get wrong: boundaries,
     empty values, wrong types, values that only an exact implementation
     handles.
6. Run your tests against your implementation (`./crucible-test
   {test_dir}/<file>`: all pass) and against the baseline
   (`./crucible-test --baseline {test_dir}/<file>`: all fail). Each test
   must fail at the baseline for the feature's sake: by assertion, or,
   when the file calls a public name the baseline does not have, because
   the file does not compile there (the helper then reports every test of
   the file as not compiled, and the upstream tests still run). Read the
   compiler output in that case: its only errors must be about the new
   names. A file that does not compile for any other reason is wrong.
7. Write the instruction following the style guide below.
8. Re-read the instruction as someone who cannot see the tests. For every
   assertion in the tests, find the sentence in the instruction that
   justifies it. If there is none, add it or remove the assertion.

## Instruction style guide

{instruction_style}

In the task's container the checkout is at `{app_dir}` (version
{base_version}), the library source is in {container_source}, and the
suite builds and runs with `{container_test_command}` from `{app_dir}`.
Use these facts in the instruction's Context and Constraints sections.

## Output

Leave these in the working directory and nothing else:

- The source change, in the working tree under {source_dirs}. Do not write
  a patch file: the pipeline takes `git diff` of the source.
- The hidden test file `{test_dir}/{feature_test_example}`. Exactly one new
  file in `{test_dir}`; do not edit existing tests.
- `crucible_out/requirements.json`:
  `[{"id": "R1", "name": "short name", "text": "the requirement"}]`
- `crucible_out/instruction.md`
- `crucible_out/meta.json` with these keys:
  - `title`: what to add, in a few words
  - `slug`: lowercase words joined by `-`, for example `duration-type`
  - `summary`: one sentence
  - `category`: `{subsystem}`
  - `change_kind`: `{change_kind}`
  - `changed_symbols`: the existing or new public names you change, a
    member as `Class::member` (for example `Value::removeMember`), a free
    function or class by its name
  - `novelty_probes`: the new names a search should not find upstream
    (for example a new member function name or a new settings key)
  - `expected_changes`: `[]`, or for a behaviour change
    `[{"test": "<test id>", "why": "one line"}]`, a test id as
    `Fixture/test` (for example `ValueTest/memberCount`)

Do not write test lists, Dockerfiles, CMake files or task configuration.
The pipeline does.

{workdir_rules}
