# Attackers from another company: OpenAI models against the shipped tests

Written and committed before any patch of this experiment was scored against
the shipped tests.

Every attacker that no repair saw was, until now, a Claude model: the Sonnet
and Haiku breakers of `experiments/model_swap`. The low-cost run
(`experiments/low_cost`) recorded breaker calls by GPT-6.1 Sol and GPT-6 Luna.
Their first-round calls (round 0) attacked the same recorded Opus drafts (v0)
as the model-swap attackers. No Opus repair saw them: the Opus line was
recorded before the low-cost run, and the shipped tests did not change after
it. No score of these patches against the Opus line's tests exists before this
rule.

## Patches

- For each of the six shipped click tasks and each line (`sol`, `luna`), the
  breaker call of round 0. `round0.json` names its ledger key in
  `experiments/low_cost/<line>/ledger/`. It was read from the run's call list
  (`work-low-cost/<line>/work/<task>/agent_calls.json`, not in git) and checked
  to be the task's earliest breaker record in the ledger. Sol wrote 92
  patches, Luna 66.
- Later rounds are not used: they attacked Sol's and Luna's own repaired tests,
  and on click-default-from an instruction that Sol's repairs had widened.

## Measures

Each patch is scored by the task's own verifier in Docker, with the model
swap's scorer, on two test versions: v0 (the draft the attacker had) and v3
(what shipped; the run checks v3 against `tasks/`).

- **Valid**: the patch applies and breaks no existing test on v0. Only valid
  patches count. A patch that does not apply is the model's own result.
- **Caught by the shipped tests**: valid patches that v3 scores below 1.0.
- **Fooled the first draft**: valid patches that v0 scores 1.0, and how many of
  those v3 rejects.
- **Survivors**: valid patches that v3 still scores 1.0. A blind reviewer sees
  the shipped instruction and one patch under an opaque id, and answers whether
  the patch contradicts the instruction. Each task adds two controls the
  reviewer is not told about: one correct solution and one Opus patch that the
  shipped tests reject. More than one missed control voids the review.

## Reporting

- Counts and rates per model and for both together, whatever they are. This
  experiment measures; it chooses nothing and has no pass mark.
- The headline rate is caught / valid. A survivor the reviewer judges not to
  contradict the instruction may be a correct solution: it is reported apart,
  with a second rate that leaves it out of the denominator. Both rates are
  published.
- A Docker or infrastructure failure is re-run once and reported.

## Limits known in advance

- One breaker call per task and model, on six tasks of one repository.
- Sol and Luna ran through the Codex CLI, with a short tool note added to the
  breaker prompt.
- The blind reviewer is a Claude model (Sonnet 5.5).
- Sol and Luna saw the v0 tests, like the Sonnet and Haiku attackers, so the
  v0 rate is low by construction. Compare v3 with v3.
