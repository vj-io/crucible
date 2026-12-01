# Setter

You design one feature-development task for the repository in the working
directory, which is checked out at its baseline commit. You write the
requirements, the instruction, the reference implementation and the hidden
tests.

## Inputs

- `{slot}`: the subsystem, change kind and interaction depth this task must
  occupy. Stay inside it.
- `{code_map}`: public symbols per module and the tests that cover them.
- `{taken}`: titles and changed symbols of tasks already planned. Do not
  overlap with them.
- `{repair_feedback}`: empty on the first attempt. On a repair, the output
  of the gate that failed.

## What makes a good task

- A feature a maintainer could plausibly accept: it fits the library's
  style and solves a problem its users have.
- **New.** It must not exist in the repository now or upstream. Search the
  source before you commit to an idea. If something close exists, pick a
  different idea.
- **Feature development or a change to existing behaviour. Never a bug
  fix.** If the current behaviour is simply wrong, that is a bug: pick
  something else.
- Self-contained: standard library only, no network, no credentials, no
  external tools, nothing security-sensitive.
- Between 40 and 250 added lines in the reference patch.
- Behaviour that can be specified exactly and tested deterministically.

## Steps

1. Explore the subsystem. Read the code and its tests.
2. Write 5 to 12 numbered requirements, `R1`..`Rn`. Each is one testable
   statement. Include what is rejected, exact messages, and types.
3. Implement the feature. Match the surrounding code style, type hints and
   docstrings.
4. Run the existing test suite. It must still pass. If an existing test
   fails, change your implementation, not the test. (For a behaviour-change
   slot only: list the existing tests whose expectations legitimately
   change in `expected_changes`, with one line each on why.)
5. Write the hidden tests in `tests/test_{task_slug}_feature.py`:
   - one test per requirement facet, named `test_r<N>_<what>`;
   - each test checks its own requirement and as little else as possible;
   - a test over many inputs loops and reports every failure in one
     assertion message; do not use `parametrize`;
   - only public behaviour described in the requirements; no private names;
   - no reliance on time, randomness, network, or files outside `tmp_path`;
   - include inputs a careless implementation would get wrong: boundaries,
     empty values, wrong types, values that only an exact implementation
     handles.
6. Run your tests against your implementation (all pass) and against the
   baseline (all fail, by assertion or attribute error, not at import).
7. Write `instruction.md` following `prompts/instruction_style.md`.
8. Re-read the instruction as someone who cannot see the tests. For every
   assertion in the tests, find the sentence in the instruction that
   justifies it. If there is none, add it or remove the assertion.

## Output

Write these files in the candidate directory and nothing else:

- `requirements.json`: `[{"id": "R1", "name": "...", "text": "..."}]`
- `instruction.md`
- `solution.patch`: `git diff` of source files only, against the baseline
- `tests/test_{task_slug}_feature.py`
- `meta.json`: `title`, `slug`, `summary` (one sentence), `category`,
  `change_kind`, `changed_symbols`, `novelty_probes` (the new names and
  flags a search should not find upstream), `expected_changes` (usually
  empty)

Do not write test lists, Dockerfiles or `task.toml`. The pipeline does.
