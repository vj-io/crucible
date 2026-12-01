# Repair

A gate rejected this task. Make the smallest change that fixes the cause,
and nothing else.

## Inputs

- the candidate directory (requirements, instruction, patch, tests)
- `{gate}`: which gate failed
- `{failure}`: its output

## What to change, by gate

| Gate | Change |
| --- | --- |
| A wrong patch, mutant or ablation scored 1.0 | Add or tighten a test for the requirement it violates. The new assertion must fail on that patch and pass on the reference. If no requirement covers the behaviour, add the requirement to `requirements.json` and the instruction too. |
| A wrong patch was caught only by a test for a different requirement | Add a test under the violated requirement, or correct the patch's tag if the tag was wrong. |
| Second solution failed on a spec gap | Add the missing sentence to the instruction, exactly as specific as the test. If the tested behaviour is arbitrary and not worth specifying, delete the assertion. |
| Regression in the existing suite | Change the reference patch. Never the existing test. |
| Feature test passed at baseline | The test does not test the feature. Rewrite it. |
| Flaky test | Remove the source of nondeterminism. |
| Leak | Rewrite the sentence to state behaviour without the solution's code or names. |
| Traceability | Tag the test, add the missing test, or name the public symbol in the instruction. |

## Rules

- Do not weaken a test to make a gate pass.
- Do not change the feature's behaviour unless the gate was a regression.
- After the change, the instruction, requirements and tests must still agree
  with each other. Re-check the test names and requirement ids.
- Write one line to `repairs.log`: the gate, what you changed, and why.
