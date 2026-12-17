# Crucible beside other ways to make coding tasks

Facts about other work come from its own public page or paper, read on 17
December 2026. "Not seen" means not on the pages we read; it does not prove
the feature is missing. The columns use different units and different kinds of
task, so this is a side-by-side, not a ranking.

| | Crucible | [SWE-smith](https://arxiv.org/abs/2504.21798) | [SWE-Universe](https://arxiv.org/abs/2602.02361) | [DeepSWE](https://arxiv.org/abs/2607.07946) | [Hacker-Fixer Loops](https://arxiv.org/abs/2606.08960) |
| --- | --- | --- | --- | --- | --- |
| Kind of task | New features | Injected bugs | Past pull requests | Original tasks written by people | Hardens existing tasks |
| Tasks | 16 from 3 repositories | 50,137 from 128 repositories | 807,693 | 113 from 91 repositories | 1,968 audited |
| Published cost | $29 to $52 of model calls per shipped task, list price | $1,360 for the set, about 3 cents each | Not seen | Not seen | Not seen |
| Wrong solutions run against each task | Yes, 45 to 73 per click task | Not seen | Not seen | Not seen | Verifier exploits |
| Cheating probes | 9 per task | Not seen | While building | Not seen | Yes, its main subject |
| Independent solution from the instruction alone | Yes | Not seen | Not seen | Not seen | Yes, a solver |
| Certificate per task | Yes | Not seen | Not seen | Not seen | Not seen |
| Rebuild without a model | Yes, byte for byte | Not seen | Not seen | Not seen | Not seen |

What the numbers say:

- **Volume is not our claim.** SWE-smith makes a bug-fixing task for cents, and
  SWE-Universe has far more tasks. Crucible spends dollars per task because
  it attacks the task before it ships.
- **The price to compare with is a purchased task.** Epoch AI interviewed 18
  people at environment startups and labs and reports "a ballpark of
  $200-$2,000 per task"
  ([January 2026](https://epoch.ai/gradient-updates/state-of-rl-envs)). That
  price covers labour and margin. Ours is model cost alone.
- **Difficulty is where others lead.** DeepSWE is built for long, hard tasks.
  All six click tasks measured easy
  ([`TECHNICAL.md` section 10](../TECHNICAL.md#10-limits-and-what-is-not-measured)).
