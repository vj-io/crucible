# Model swap: can cheaper models do the two most expensive jobs?

Written and committed before any call of this experiment ran.

Breaker and repair runs are 66% of the click line's list-price model cost
(`evidence/cost/cost.json`). Both ran on Claude Opus 5.5. This experiment
gives the same recorded inputs to Claude Sonnet 5.5 and Claude Haiku 5.5.

## Arms

Six shipped click tasks. One call per task, role and model; no retries for a
poor result.

| Role | Input (identical for every model) | Opus arm | New arms |
| --- | --- | --- | --- |
| Breaker, round 0 | the setter's first draft: reference, instruction, tests | the recorded call | Sonnet, Haiku |
| Repair, round 1 | the same draft plus the recorded round-0 gate failures | the recorded call | Sonnet, Haiku |

`run.py identity` must rebuild the recorded Opus ledger key for all 12 calls
before any new call runs. The key hashes the model, prompt and inputs, so a
match proves that only the model changes.

## Measures

Every patch is scored by the task's own verifier in Docker, on these test
versions: v0 (first draft), v1, v2, v3 (after each recorded Opus repair; v3
is what ships), and v1 as repaired by Sonnet and by Haiku.

- **Hole**: a wrong patch that applies, breaks no existing test and scores 1.0.
- **Confirmed hole**: a hole in v0 that some later test version rejects, or
  that a blind reviewer who sees only the instruction and the patch finds to
  contradict the instruction.
- **Known holes closed**: of the recorded round-0 Opus patches that are holes
  in v0, the share each repaired v1 rejects.
- **Unseen attacks caught**: of the valid patches written by the Sonnet and
  Haiku breakers, the share a test version rejects. No repair call saw them.
- **Correct solutions accepted**: independent solver and calibration patches
  that score 1.0 on the shipped tests, re-scored on each v1.

## Decision rule

- **Repair**: a cheaper model is acceptable when its v1 passes the pre-gate
  (nop 0.0, reference 1.0) on all six tasks, closes known holes and catches
  unseen attacks at a rate no more than 5 percentage points below Opus, and
  accepts at most one correct solution fewer than Opus.
- **Breaker**: a cheaper model is acceptable when it finds at least 80% as
  many confirmed holes as Opus over the six tasks.
- In each role, recommend the cheapest acceptable model. If none is
  acceptable, recommend Opus and say so.

A call that ends with no usable output is the model's own result and counts
as zero. An infrastructure failure (no answer, Docker error) is re-run once
and reported.

## Limits known in advance

- The v0 rate on unseen attacks is low by construction: the attackers could
  read and run v0. Compare v1 to v3 with each other, not with v0.
- One call per cell on six tasks of one repository: no significance claim.
- The Opus calls ran at effort `xhigh`, the host session's setting; the new
  calls run at the host's setting for those models, recorded per call in
  `evidence/cost/usage.json`. The arms compare the set-ups, not bare models.
- No full pipeline run on the cheaper models is part of this experiment. A
  cost for such a run is an estimate.

## Change after registration (17 December 2026, before any score existed)

The Sonnet and Haiku repairs of v1 are not scored on the Opus breaker's
round-1 and round-2 patches. No measure or rule above uses those scores. They
are still scored on the round-0 Opus patches, the Sonnet and Haiku patches and
the correct solutions. v0 to v3 are scored on every patch, as written above.

## Reporting added (17 December 2026, while scoring ran, before any blind verdict)

No decision rule changes here.

- The blind reviewer judges a v0 hole by the v0 instruction, which is the one
  the attacker had. It also judges every unseen patch that the shipped tests
  still accept, by the shipped instruction, because such a patch may be
  correct. Each task adds two controls that the reviewer is not told about: a
  correct patch and a wrong one. "Cannot tell" counts as no contradiction.
- The share of rejected patches per version is reported for two groups. Each
  Opus patch was shown to the repair after it, so that share reaches 100% by
  construction. Only the Sonnet and Haiku patches, from v1 on, are held out.
- `summary` refuses to run unless v3 equals the shipped tests and rejects every
  patch the certificates say it rejects.

## Correction (17 December 2026, after the cheaper repairs were scored, before any blind verdict or summary)

Haiku's repair of `click-registration-order` fails the pre-gate: three tests it
added already pass on the unchanged code, so no test list is written. This is
the model's own result, so it was not re-run. Such a version scores every patch
0.0, the correct ones too. Read as "rejected", that would have shown Haiku
catching every attack on the task, and would have confirmed every breaker's
holes there. Both errors favour the cheaper models. So a version that fails its
pre-gate now counts as catching nothing and confirms nothing.

- The blind review counts only if at least 11 of its 12 controls are right.
- Also reported, outside the rule: of the unseen patches that scored 1.0 on
  the first draft, how many each later version rejects.

**Who reviewed (added 2026-12-17, after the review).** The blind review was done
by two Claude Sonnet 5.5 agents, not by people. Each patch was judged by one of
them, from a packet with the instruction and the patch only. All 12 controls
came back right. Sonnet also wrote 10 of the 14 patches that the shipped tests
still accept. The pick does not depend on the review: Sonnet's attack misses
the 80% line even with all 8 of its reviewed holes confirmed.
