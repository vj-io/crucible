# Kickoff prompt for Claude Code

Paste everything below the line into Claude Code, opened at the root of a
new git repository that contains this kit.

---

You are building **Crucible**, a coding-task factory for the Innodata AI
Hackathon, Track 1. The full specification is in this repository. The
submission deadline is 6 December 2026, 11:55 PM IST, so prefer a complete,
reliable pipeline over a clever, partial one.

**Read first, in this order:** `docs/spec/GOAL.md`, `CLAUDE.md`,
`docs/OFFICIAL_REQUIREMENTS.md`, `docs/IMPLEMENTATION_PLAN.md`,
`docs/ARCHITECTURE.md`, `docs/VALIDATION_AND_QUALITY.md`,
`docs/HARBOR_TASK_SPEC.md`, `docs/TASK_TAXONOMY.md`. Then look at the worked
example in `examples/tasks/click-bytesize-type/` and at
`tools/local_gate.py`, which already implement the verifier and the first
gates.

**Then do this:**

1. Run the day-1 checks in `docs/IMPLEMENTATION_PLAN.md` (phase 0). They
   need Docker and `harbor==0.25.*`. Report the result of each check before
   going further. If the separate-verifier check fails, apply the fallback
   in `docs/HARBOR_TASK_SPEC.md` and record it in `docs/DECISIONS.md`.
2. Build phases 1 to 7 in order. After each phase, run its acceptance test
   and show me the output. Do not start a phase while the previous one is
   failing.
3. Commit after each phase with a message that names the phase.

**Constraints that are easy to get wrong:**

- The baseline commit, Harbor version and reward formula are fixed. See
  `CLAUDE.md`.
- Tasks are feature development or changes to existing behaviour. Bug fixes
  are out of scope. A feature must not exist upstream.
- Never edit a generated task by hand, and never weaken a gate to pass a
  task. Reject it and log why.
- The five shipped tasks must differ in behaviour, rules or interactions.
  The variation planner in `docs/TASK_TAXONOMY.md` decides what to build, not
  the order ideas happen to arrive in.
- Every model call goes through the ledger so that `make replay` works
  without API keys.
- Every number shown to a judge is computed from `evidence/`.

**How to use models:** agents run through the `claude` CLI in headless mode.
Check `claude --help` for the current flags before writing the wrapper, and
keep the wrapper in one module (`crucible/agents/runner.py`) so the command
line is defined once. Use the strongest model for the setter and judge, and
a second, different model tier for the blind solver so the second solution
is independent. Record the model name of every call in the ledger.

**When you finish a phase**, give me: what was built, the acceptance test
output, anything you could not verify, and any decision you recorded.

Start with phase 0 now.
