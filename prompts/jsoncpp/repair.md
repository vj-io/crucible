# Repair

A gate rejected this task. Make the smallest change that fixes the cause,
and nothing else.

## The candidate, in your working directory

- The C++ library at its baseline commit with the task's reference
  implementation applied (uncommitted) in the library source
  ({source_dirs}). The pipeline takes `git diff` of the source as the new
  reference patch, so leave your source changes in the working tree.
  Change existing files only: a new `.cpp` file is never compiled, and
  `src/lib_json/CMakeLists.txt` is put back to the baseline before
  grading.
- The hidden tests: `{test_dir}/{feature_test_file}`. Edit this file in
  place; do not add other test files or edit existing upstream tests
  (`main.cpp` among them). It is compiled by being included at the end of
  `{test_dir}/main.cpp`; each test is
  `JSONTEST_FIXTURE_LOCAL(<Fixture>, test_r<N>_<what>)` on the file's own
  fixture.
- `crucible_out/instruction.md` and `crucible_out/requirements.json`
  (`[{"id": "R1", "name": "...", "text": "..."}]`), and
  `crucible_out/meta.json`. Edit them in place when the fix needs it.

## What failed (round {round})

{failure}

## What to change, by failure

| Failure | Change |
| --- | --- |
| A wrong patch, mutant or ablation survived (scored 1.0, or was not caught by a test tagged with the requirement it violates) | Add or tighten a test for the requirement it violates, named `test_r<N>_...`. The new assertion must fail on that patch and pass on the reference. If no requirement covers the behaviour, add the requirement to `requirements.json` and the instruction too. |
| A wrong patch was caught only by a test for a different requirement | Add a test under the violated requirement. |
| Second solution failed on a spec gap | Add the missing sentence to the instruction, exactly as specific as the test. If the tested behaviour is arbitrary and not worth specifying, delete the assertion. |
| Regression in the existing suite | Change the reference implementation. Never the existing test. |
| Feature test passed at the baseline | The test does not test the feature. Rewrite it. |
| Flaky test | Remove the source of nondeterminism. |
| Leak | Rewrite the sentence to state behaviour without the solution's code or names. |
| Traceability | Tag the test, add the missing test, or name the public symbol in the instruction. |
| Judge rubric | Fix what the reason names, in the instruction or the tests. |

## Rules

- Do not weaken a test to make a gate pass.
- Do not change the feature's behaviour unless the failure was a
  regression.
- After the change, the instruction, requirements and tests must still
  agree with each other. Re-check the test names and requirement ids.
- Check your work: `./crucible-test {test_dir}/{feature_test_file}` must
  pass on the reference, `./crucible-test --baseline
  {test_dir}/{feature_test_file}` must fail (by assertion, or because the
  file calls a public name the baseline lacks and does not compile
  there), and `./crucible-test` (the whole suite) must pass.
- Write one line to `crucible_out/repairs.log`: the gate, what you
  changed, and why.

{workdir_rules}
