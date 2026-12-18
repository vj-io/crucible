# Low-cost run: the whole loop on cheaper models from another provider

Written and committed before any scored call of this experiment. One trial
task (below) ran first.

The model swap (`experiments/model_swap`) replaced one call at a time, so its
cost per task is an estimate. This experiment runs the pipeline's own loop from
start to end on OpenAI models and measures what it costs and how good the
hidden tests are.

## Lines

| | Opus line (recorded, what ships) | `sol` line | `luna` line |
| --- | --- | --- | --- |
| Draft (setter) | Opus 5.5 | the same recorded Opus drafts | the same recorded Opus drafts |
| Attack, judge, repair | Opus 5.5, effort `xhigh` | GPT-6.1 Sol, `xhigh` | GPT-6 Luna, `xhigh` |
| Requirement removal, blind solver | Sonnet 5.5 | GPT-6 Luna, `xhigh` | GPT-6 Luna, `xhigh` |

- All eight recorded click drafts go through each line: six that the Opus line
  shipped, one that it rejected in the loop (`click-nushell-complete`) and one
  that passed the loop but was dropped for changing the same code as another task
  (`click-argument-show-default`). Same prompts, same gates and thresholds,
  same number of rounds. Only the models and the program that runs them change.
- The calls run through the Codex CLI on a ChatGPT login, with no API key. That
  login does not offer OpenAI's newest models (GPT-6.2 Sol, GPT-6.3 Astra).
  GPT-6.1 Sol has the same list price as GPT-6.2 Sol.
- Codex has a shell and a patch tool but no separate file tools, so each prompt
  is preceded by a short note that says so (`CODEX_NOTE` in
  `crucible/agents/runner.py`).

## Measures

- **Shipped**: the draft passes every Must gate after the closing round.
- **Unseen attacks caught**: the 146 valid wrong patches that Sonnet and Haiku
  wrote against these same six drafts in the model swap. No repair in any line
  saw them. The shipped Opus line rejects 132 of them (90.4%). A task that a
  line does not ship counts as catching none of its patches.
- **Correct solutions accepted**: the 39 independent correct solutions of the
  model swap that a line's final tests score 1.0.
- **Opus attacks caught**: the 290 Opus patches. The new lines never saw them,
  but the Opus line's repairs did, so this is reported for the new lines only
  and is not a comparison.
- **Cost**: OpenAI's list price for every call of a line, failed and repeated
  calls included, plus the recorded $18.11 for the eight Opus drafts, divided by
  the number of the six common tasks that ship. If one of the other two
  drafts ships here, it is reported apart and does not lower the cost. Input
  that was not read from the cache is priced at the higher cache-write price,
  because Codex does not report cache writes. Docker time is not included.

## Decision rule

A line does the same job when all three hold:

1. at least five of the six common tasks ship;
2. it catches at least 85.4% of the unseen attacks (no more than 5 points below
   the Opus line);
3. it accepts at least 38 of the 39 correct solutions.

Recommend the cheapest line that does. If neither does, recommend the Opus line
and say so.

## Limits known in advance

- One run per draft on one repository: no significance claim.
- The first draft of every task is Opus's work. The saving is on the loop.
- The lines differ in model and host program together, and one provider's
  `xhigh` is not another's. They compare
  set-ups, not bare models.
- The unseen attacks were written by Sonnet and Haiku against the first draft.
- The sandbox lets an agent read files outside its working directory. The
  prompts forbid it, and every command is logged. A call that read the shipped
  tests, the solutions or another run's patches is reported and its task is
  scored as not shipped.

## Trial

`click-nushell-complete`, the draft rejected in the loop, ran first on both
lines at effort `medium`, to check the sandbox, the helper scripts and the
token counts. It is not one of the six scored tasks. Its calls are in `trial/`
and count in no result.

What it showed: Luna wrote 10 wrong patches, the draft's tests caught all 9
valid ones, and the draft shipped unchanged for $0.02. Sol's 12 patches all
fooled the same tests, for $0.15. So the attacker decides how much a task
improves. Both lines were then set to `xhigh`, the Opus line's setting, and the
trial was stopped after Sol's first repair.

## Interruption, 18 December 2026

Written before any quality score of either line was computed. What had been
seen: calls, costs, and which drafts shipped or not.

The login's usage limit ran out about three hours into the first attempt. From
then on every call of both lines was refused, 96 in all, and the pipeline
treated each refusal as a failed agent. Those outcomes say nothing about the
models, so every status of that attempt is void, the good ones too.

- The run starts again from the drafts with the same command. The 86 calls that
  had finished are read from the ledger, not asked again. No finished call
  followed a refusal in the same task.
- A refused call is now repeated every ten minutes until the limit resets. It
  is counted as refused, not as a failed call of the model.
- Four refused calls had worked for 23 to 631 seconds before the refusal. Codex
  reports no tokens for them, so they are missing from the cost. Their full
  repeats are in it.
- To save quota, the six common tasks of the `sol` line run before its other
  two drafts. Nothing else in the rule changes.

## Cost basis, 18 December 2026

Written after both lines had been scored: the `luna` line failed rule 2 and the
`sol` line failed rules 2 and 3. This changes no verdict.

The `sol` line ran its six common tasks and not its other two drafts: it had
failed the rule, and the two drafts would have cost another quota window to
measure the price of a set-up that is not recommended. So cost per task is
compared on the six common tasks for every line, the Opus line included: each
line's calls on those six tasks, failed and repeated calls included, plus each
task's own recorded Opus draft, divided by the tasks shipped. The Opus line's
figure over all eight drafts, $29.41, is reported beside it.

## Note on the correct solutions, 18 December 2026

Found after scoring, and not foreseen when the rule was written. The 39
correct solutions are the model swap's: calibration and blind-solver patches
written for the instruction the Opus line shipped, kept because they score
1.0 on its tests. So the Opus line accepts all 39 by construction, and a line
whose repairs change the instruction can lose some for that reason alone. The
`sol` line also fails rule 2, which does not depend on them.
