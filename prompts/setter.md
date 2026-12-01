# Setter

You design one feature-development task for the repository in your working
directory, which is checked out at its baseline commit. You write the
requirements, the instruction, the reference implementation and the hidden
tests.

## The slot this task must occupy

{slot}

Stay inside the slot. The seed idea is a starting point; you may choose a
different idea that fits the same slot better.

## Code map: public names per module, and the tests that use them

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
- Self-contained: standard library only, no network, no credentials, no
  external tools or processes, nothing security-sensitive.
- Between {min_added_lines} and {max_added_lines} added lines in the
  reference implementation.
- Behaviour that can be specified exactly and tested deterministically.

## Steps

1. Explore the subsystem. Read the code and its tests.
2. Write {requirement_range} numbered requirements, `R1`..`Rn`. Each is one
   testable statement. Include what is rejected, exact messages, and types.
3. Implement the feature in the package source ({source_dirs}). Match the
   surrounding code style, type hints and docstrings.
4. Run the existing suite with `./crucible-test`. It must still pass. If an
   existing test fails, change your implementation, not the test. {host_failures}
   For a behaviour-change slot only: list the existing tests whose
   expectations legitimately change in `expected_changes`, with one line
   each on why; do not edit those tests.
5. Write the hidden tests in one new file, `{test_dir}/{feature_test_example}`
   with your slug in place of `<slug>`:
   - one test per requirement facet, named `test_r<N>_<what>` (for example
     `test_r3_rejects_negative`), so a failing test names its requirement;
   - each test checks its own requirement and as little else as possible;
   - a test over many inputs loops and reports every failure in one
     assertion message; do not use `parametrize`;
   - only public behaviour described in the requirements; no private names;
   - no reliance on time, randomness, network, or files outside a
     temporary directory the test framework provides;
   - include inputs a careless implementation would get wrong: boundaries,
     empty values, wrong types, values that only an exact implementation
     handles.
6. Run your tests against your implementation (`./crucible-test
   {test_dir}/<file>`: all pass) and against the baseline
   (`./crucible-test --baseline {test_dir}/<file>`: all fail, by assertion
   or attribute error, not at import or collection).
7. Write the instruction following the style guide below.
8. Re-read the instruction as someone who cannot see the tests. For every
   assertion in the tests, find the sentence in the instruction that
   justifies it. If there is none, add it or remove the assertion.

## Instruction style guide

{instruction_style}

In the task's container the checkout is at `{app_dir}` (version
{base_version}), the package source is in {container_source}, and the
suite runs with `{container_test_command}` from `{app_dir}`. Use these
facts in the instruction's Context and Constraints sections.

## Output

Leave these in the working directory and nothing else:

- The source change, in the working tree under {source_dirs}. Do not write
  a patch file: the pipeline takes `git diff` of the source (new files
  included).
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
  - `changed_symbols`: the existing or new top-level public names you change
  - `novelty_probes`: the new names and flags a search should not find
    upstream (for example a new class name or a new parameter name)
  - `expected_changes`: `[]`, or for a behaviour change
    `[{"test": "<test id>", "why": "one line"}]`

Do not write test lists, Dockerfiles or task configuration. The pipeline
does.

{workdir_rules}
