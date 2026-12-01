# Decisions

Each entry: the decision, the reason, and the evidence it rests on.

## Phase 0: day-1 checks (1 December 2026)

Machine: macOS (x86_64), Docker 29.7.2 (linux/x86_64 VM, 16 CPUs, 8 GB),
Python 3.12.13, `harbor==0.25.0`, `pytest==9.2.0`.

| # | Check | Result |
| --- | --- | --- |
| 0.1 | Pre-gate on the worked example | Pass. Run through the Docker sandbox (below): all 33 scenario rewards equal `examples/evidence/click-bytesize-type/local_gate.txt` exactly |
| 0.2 | `harbor lint` (default rules) on the example | No findings, exit 0 |
| 0.3 | `harbor run -a nop` on the example | Reward 0.0; `grade.json`: `regression_ok: true`, `f2p_passed: 0`, `p2p_total: 2434` |
| 0.4 | `harbor run -a oracle` on the example | Reward 1.0; 25 of 25 feature tests pass |
| 0.5 | Separate-verifier hand-off | Works: the oracle's `/app/src` reached the verifier (25/25). No fallback needed |
| 0.6 | Privilege drop | `pytest.log` first line: `pytest runs as: nobody` |
| 0.7 | Solve script path | `git apply /solution/solution.patch` worked (0.4) |
| 0.8 | `harbor lint --select ALL` | Two findings as predicted (`unpinned-image` x2, `root-agent`). Fixed in the templates, see below |
| 0.9 | `claude --help` | Headless: `-p`, `--model`, `--output-format json`, `--permission-mode`, `--allowedTools`, `--safe-mode`, `--no-session-persistence`, `--permission-prompts none` |

## The base image is pinned by digest

`python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64`
(the multi-arch index digest, so judges on arm64 and x86_64 get the same
image). Fixes `unpinned-image`.

## The agent runs as a non-root user

`templates/environment/Dockerfile.j2` creates `agent` (uid 1000) and gives
it `/app`; `templates/task.toml.j2` sets `[agent] user = "agent"`. Fixes
`root-agent`. The verifier still runs as root (it must, to drop pytest to
`nobody` and keep the reward file out of its reach).

## Tier-1 gates run in Docker, not on the host

The kit's pre-gate ran the suite on the host. On a Mac that measures a
different platform from the one Harbor and the judges use (Linux,
`python:3.12-slim-bookworm`), and the privilege drop needs `runuser`, which
macOS lacks. `crucible/sandbox.py` therefore runs every tier-1 scenario in a
fresh container built from the task's own verifier Dockerfile, with the
network off, and copies only the artifact directory (`/app/src`) from the
patched copy into the pristine checkout, the same hand-off Harbor's separate
verifier makes. Evidence: the worked example's 33 scenarios give the same
rewards as the kit's Linux host run (scratch run, 125 s at 6 containers).

Consequence: a judge needs Docker and nothing else to re-run every gate,
on any OS.

## Model access goes through a file-queue bridge served by Claude Code subagents

The plan was `claude -p --safe-mode` on a subscription login (that backend is
still in `crucible/agents/runner.py`). The login was not available for this
run and no API key exists for the project, so every call went through the
`bridge` backend: the pipeline writes a request file, a Claude Code subagent
of the named model (Opus 5.5 for setter, breaker, judge and repair; Sonnet
5.5 for ablator and solver) executes it, and `tools/bridge.py respond`
records the answer in the ledger. TECHNICAL.md section 5 has the details and
the limits (confinement rests on instructions, not on a sandbox). The ledger
makes every later step (verify, replay) independent of any model access.

## A closing round after the last repair

The guide allows two repair rounds. In run 3 the breaker's last round left
survivors at reward 1.0 that no repair had seen, and the Should-gate rule
shipped the tasks anyway. The stricter reading: a task should not ship with
a known wrong patch that scores 1.0 if one more repair can close it. So
after the last round the pipeline runs one closing repair on the open
failures, then re-scores every gate on the existing attack patches. It makes
no new breaker or solver call, so the attack set is not moved to suit the
repair. `budgets.closing_round` switches it off.

## Two tasks may not change the same top-level symbol

docs/TASK_TAXONOMY.md rule 4 says no two shipped tasks change the same
top-level symbol, and the gates (not a person) decide which tasks ship.
After packaging, the set step walks the packaged tasks in planner slot
order and keeps a task only if it shares no top-level symbol with a task
already kept. A task that collides is rejected at G16 with the symbol and
the earlier task named in `rejected/<id>/reason.json`, and its package is
removed. In this run `click-argument-show-default` (slot s04) changed class
`Option`, as did `click-unique` (slot s02), so s04 was rejected. Slot order
is the planner's own priority order, which makes the choice deterministic
and replayable.
