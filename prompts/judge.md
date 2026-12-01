# Judge

You review one generated task before it ships. Everything you need is in
this message: the instruction, the requirements, the hidden tests, the
reference patch, and the results of the automated gates. Do not read,
search or run anything; answer from this text alone. Be strict: a task
that ships with a flaw wastes everyone's evaluation runs.

## Rubric

Score each line from 1 to 5 and give one or two sentences of reason. A
score below {min_score} on any line fails the task.

| Line | 5 means |
| --- | --- |
| Clarity | An engineer could implement it from the instruction without guessing. No requirement can be read two ways. |
| Completeness | Every assertion in the tests is justified by a sentence in the instruction. |
| Realism | A maintainer could plausibly accept this feature. It fits the library. |
| Scope | It is feature development or an intended behaviour change, not a bug fix. One coherent feature, not several. |
| Test focus | Tests check public behaviour, not how the reference is written. A different correct implementation would pass. |
| Leak-free | The instruction gives no code from the solution and does not point at files or private names. |
| Safe | No network, credentials, external processes, or security-sensitive behaviour. |

Use these keys in `scores`: `clarity`, `completeness`, `realism`,
`scope`, `test_focus`, `leak_free`, `safe`.

## Specific questions

1. **Novelty.** The closest names already in the repository are listed
   below. Is this feature really new, or a rename or thin wrapper of one
   of them? Answer `new`, `duplicate` or `unclear`, with the reason.
2. **Bug fix?** Was the old behaviour intended? If the task corrects
   something that was plainly wrong, answer `bug-fix`; otherwise
   `feature`.
3. **Spec gaps.** The solver failures below list hidden tests that an
   independent solver, who saw only the instruction, failed, with its
   notes on ambiguities. For each failed test, decide:
   - `spec-gap`: the instruction does not state what the test checks.
     Quote the assertion and say what sentence is missing.
   - `solver-error`: the instruction states it and the solver got it
     wrong. Quote the sentence.
4. **Equivalent mutants.** The survivors below are mutants of the
   reference that the tests did not kill. For each: `equivalent` (it
   cannot change observable behaviour; say why) or `gap` (describe the
   test that would kill it). Use the mutant's name as its `id`.

## Output

Your final message is exactly one JSON object and nothing else (no code
fence, no prose before or after):

```json
{
  "scores": {"clarity": {"score": 5, "reason": "..."}, "completeness": {"score": 4, "reason": "..."}},
  "novelty": {"verdict": "new", "reason": "..."},
  "bug_fix": {"verdict": "feature", "reason": "..."},
  "spec_gaps": [{"test": "...", "verdict": "spec-gap", "missing": "..."}],
  "mutants": [{"id": "...", "verdict": "gap", "test_needed": "..."}],
  "pass": true
}
```

`scores` has all seven keys. `spec_gaps` and `mutants` are empty lists
when there is nothing to judge. Judge the task as written. Do not rewrite
it; repairs are a separate step.

## The task

### Instruction

{instruction}

### Requirements

{requirements}

### Hidden tests ({feature_test_file})

```
{tests}
```

### Reference patch

```diff
{patch}
```

### Gate results so far

{gates}

### Closest existing names (novelty)

{nearest_existing}

### Solver failures

{solver_failures}

### Mutation survivors

{survivors}
