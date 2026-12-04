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

## An instruction-only repair when the closing judge fails

The closing round can add tests to close a breaker survivor, and the judge
then scores the instruction against tests it has not seen. In run 3 that
left `click-table` with clarity 3 and completeness 3: two tests checked
behaviour the instruction did not state. No later step could fix it. The
stricter reading: a shipped task's instruction must state what its tests
check. So when the closing round's G12 fails, one more repair runs with the
tests and the reference frozen: only `instruction.md` and
`requirements.json` are taken from it, and the judge scores the result.
The attack set, the tests and the reference stay exactly as the closing
round left them, so no gate result can move to suit the repair. If the
judge still fails, the task ships with G12 failed and declared, as any
Should gate. It runs only for a task that will ship: when a Must gate still
fails after the closing round, the task is rejected and no instruction-only
repair runs, so it never becomes a third try at a Must gate.

## The patch-size range is a pass condition

TECHNICAL.md lists "patch size in range" as a G14 pass condition, while the
gate only recorded a warning. The stricter reading wins: a reference patch
outside 40 to 250 added lines now fails G14. No candidate in run 3 was ever
outside the range, so no task's history changes.

## A canary that code under test cannot pick out

A technical review showed that a patch which forces every failed test to
pass, except tests whose name contains "canary", scored reward 1.0 under the
official `harbor run`. The canary's name was the only thing that set it
apart. Now:

- the canary file is named like a hidden feature test file
  (`test_<words>_feature.py`) and holds one test named like a requirement
  test (`test_r<k>_<word>_<word>`); it imports the package and asserts an
  attribute no solution adds. The nonce picks the words.
- while pytest runs as `nobody`, the tests directory is closed to it, so code
  under test cannot read `fail_to_pass.json` or `canary.json` to choose
  which tests to fake.
- after pytest, every process `nobody` left behind is killed before the
  report is copied.
- three new tamper probes (t7 to t9) try each route: spare tests named
  "canary", fake only feature-file tests, fake only the listed tests.

Where the new probes run. The forge's G9 gate keeps the six probes it had
when the tasks were generated. Its metrics are part of every judge prompt,
so adding probes there would change the ledger key of every recorded judge
call and turn `make replay` into a new run. The probes test the verifier,
which every task ships byte for byte, so they run where the shipped
packages are checked: `make verify` runs all nine on every task, and the
Docker test suite runs them on the worked example. The canary has one test,
as before, for the same reason: G1 reports the canary count.

What remains: code that tells the canary apart by reading test bodies, or by
file size, can still forge a pass. The tests and the code share one
interpreter, so in-process forgery cannot be ruled out; the canary raises
its cost from one string test to reading and judging the hidden tests.

## Repository hooks in the core; click unchanged (3 December 2026)

To prove the pipeline supports all three allowed repositories, zod
(TypeScript, vitest) and jsoncpp (C++, ctest) must run every stage, not only
the baseline. The core assumed Python, pytest and click in a dozen places:
`*.py` globs, a Python canary, `import` parsing with
`sys.stdlib_module_names`, pytest test-function names, `python -m pytest` in
prompts and allowed tools, one artifact path, one runner log name, shared
templates and prompts only. Each became a member of `RepoAdapter`, and
click's code for it moved behind `ClickAdapter` (Python helpers in
`crucible/adapters/python_lang.py`). `docs/ADAPTERS.md` lists every member.

- **Required hooks, not `getattr` fallbacks.** A fallback in the core would
  quietly apply click's behaviour to another language. A required member
  fails loudly instead: `BaselineOnlyAdapter` raises
  `NotImplementedError("baseline stage only")` for each hook a zod or
  jsoncpp adapter has not filled in yet.
- **Per-repository files.** `templates/<name>/` and `prompts/<name>/`
  override the shared file of the same name; click has neither, so it
  keeps the shared files.
- **Output roots.** Every Makefile target passes `OUT=` through as `--out`,
  so another repository runs in its own root (`portability/<name>`) and
  `make replay` can compare that root's tasks. The report counts only the
  ledger calls of candidates named `<repo>-...`.
- **Click is byte-identical.** The shipped tasks, their certificates and
  `make replay` depend on it. Measured on this change: every click agent
  prompt kind (31 renders over six agents) gives the same prompt, ledger key
  inputs, allowed tools, agent environment and helper scripts as the base
  commit; the report stage rebuilds all 6 shipped certificates byte for byte;
  the lists stage, re-run in Docker on all 8 click candidates, rewrites their
  64 verifier files byte for byte, and the package stage then rebuilds the 84
  package files of the 6 shipped tasks byte for byte (`certificate.json` is
  the report's to write). One setting moved without changing what
  runs: `PYTHONDONTWRITEBYTECODE=1` was set by the core for every agent and
  every quick pass; it now comes from click's `host_env` and
  `quick_test_command`.
- **Lint scope.** `ruff check .` and `ruff format --check .` failed on the
  base commit on code agents wrote (`rejected/`, kept as evidence) and on
  the worked example's frozen scripts (`examples/evidence/`). Those
  directories are excluded rather than edited (CLAUDE.md rule 2 keeps
  rejections as they are). `docs/ARCHITECTURE.md` had code blocks ruff 0.17
  formats; they were formatted.

## G7's quick pass stops after the feature tests (3 December 2026)

Each mutant's first scenario ran the hidden feature tests and, when they
passed, the whole `test.sh` in the same container, all inside the 120 s
quick timeout. A repository whose full verifier takes longer than that
(the zod session reports 150 to 250 s for zod) saw every quick-pass
survivor time out, and a timeout counts as killed. The first scenario now
stops after the feature tests either way. A survivor goes to the full
verifier in a scenario of its own with the default timeout (900 s), the
re-run G7 already had. This removes false kills, so the gate is stricter,
not weaker (CLAUDE.md rule 2), and a survivor no longer runs the full
verifier twice.

The quick pass's `chmod -R a+rX "$APP_DIR"` now touches only the entries
whose mode it changes: chmod on overlayfs copies each file up. Measured in
fresh containers: in zod's image (71,999 entries under `/app`) `chmod -R`
took 81.6 s and the selective walk 0.21 s, and no entry under `/app` needed
a change in the click, zod or jsoncpp image. A test compares the result
with `chmod -R a+rX` on every mode pattern.

Click is unchanged: G7 re-run with the new script on `click-default-from`
and `click-table`, the two candidates with a recorded timeout (120
mutants), gives every recorded row unchanged. Both timed-out mutants hang
inside the feature tests, so they still time out at 120 s.

## Full zod and jsoncpp adapters, outside `tasks/` (3 December 2026)

The official rules ship tasks from exactly one repository, so `tasks/` stays
click-only. To show the pipeline itself is not click-bound, zod (TypeScript,
vitest) and jsoncpp (C++, CMake) got full adapters that run every stage into
their own output roots, `portability/zod/` and `portability/jsoncpp/`. Each
adapter's own decisions, with their measurements, are in the "Decisions"
section of `docs/adapters/zod.md` and `docs/adapters/jsoncpp.md`; the ones a
reviewer is most likely to question:

- **zod grades on the `packages/zod` project with its typecheck.** The whole
  workspace suite (docs site, packaging and bundle-size projects, and a
  `compile-mode` re-run of the same tests) took about 355 s a run; the
  library project alone runs in about 120 s with every type test still
  graded. Tests are not dropped to hide failures: the stable-pass list
  handles those.
- **A zod typecheck that does not finish scores 0.0.** At node's default heap
  in a 2 GB container tsc died and vitest still reported "no errors". The
  verifier sizes the heap from the container's memory and the canary has a
  type-only test that only a completed typecheck fails. The root
  `evidence/baseline-zod/` (baseline stage, before this adapter) was measured
  with that silent failure; `portability/zod/evidence/baseline-zod/` replaces
  it for every later stage.
- **jsoncpp's hidden tests are `#include`d into `main.cpp`.** Test
  registration in `src/test_lib_json` is private to `main.cpp`, so a hidden
  file compiled on its own builds but its tests never run. Every test runs in
  its own process and a test with no `OK` line (crash, timeout, failed build)
  counts as failed.
- **jsoncpp's verifier image builds Debug, the shared library only.** Each
  gate scenario rebuilds what a patch changed; after a header change a
  Release build of three library variants took 99 s and this build 14 s,
  which keeps G7's 120 s quick pass meaningful.
- **Both verifiers restore everything that is not agent-editable source**
  (tests, test helpers, build and test configuration, manifests) to the
  pinned commit after Harbor copies the artifacts, because in both
  repositories tests sit inside the copied source trees.
- **Clones carry full upstream history.** `repos/zod` and `repos/jsoncpp` were
  one-commit clones, so G13's upstream-HEAD search saw only the pin. Both
  now have full history with `HEAD` at the upstream tip (zod
  `9758cb66f47e`, 2026-12-02; jsoncpp `93acc7b15504`, 2026-10-26), as
  `repos/click` already had. `make setup REPO=<name>` makes such a clone
  from the URL in `config/crucible.yaml` and checks that the pinned commit
  is in it.

## Difficulty from the overall blind-solver solve rate (4 December 2026)

- **What is measured.** `crucible calibrate` runs G5's blind solver (same
  prompt, a workdir with only the baseline checkout and `instruction.md`)
  three times on each of `claude-haiku-5-5` and `claude-sonnet-5-5` for every
  shipped task, and scores each patch with the task's own verifier, as G5
  does. An attempt solves the task when its reward is 1.0.
- **The mapping, fixed before any calibration attempt ran.** This entry and
  `crucible/stages/calibrate.py` were committed before the first calibration
  call was recorded. The rate is attempts solved over attempts evaluated,
  across every model and attempt. Easy if the rate is at least 2/3, medium if
  it is at least 1/3, hard below that. With six attempts: 4 to 6 solved is
  easy, 2 or 3 medium, 0 or 1 hard. The difficulty is `unknown` when fewer
  than half the planned attempts could be evaluated.
- **Why thirds.** Equal-width bins over the one number the brief asks for,
  with no prior about which model solves what, and no threshold chosen with
  results in view. Six samples make the labels coarse, so the per-model
  counts sit beside them in `evidence/<task>/calibration.json`, the
  certificate and `difficulty_source`. A reader who prefers the per-model
  rule in `docs/VALIDATION_AND_QUALITY.md` (easy when the smaller model
  solves two of three) can apply it to those counts.
- **The denominator.** An attempt whose model call failed for a reason that
  is not the model's own work (bridge error, timeout, usage limit), or whose
  scoring could not read the verifier's logs, is excluded and counted as
  excluded. An attempt that changed no source counts as unsolved.
- **Haiku and Sonnet, not Opus.** Cost, and an Opus that solves everything
  would not separate the tasks. Haiku gives the spread.
- **Ledger keys.** Calibration calls use the agent name `calibration` and
  carry the model and attempt number in their inputs, so no two attempts
  share a key and none collides with the forge's own solver calls. A replay
  reads them from the ledger like every other call.

## `make verify` treats a declared G8 failure like any declared Should gate (5 December 2026)

- **What changed.** The `wrong` column joins G6 (ablation, a Must gate) and
  G8 (breaker, a Should gate). It used to fail on any wrong patch at reward
  1.0, while the `tamper` and `2nd-sol` columns already accepted a Should
  failure the certificate declares. A shipped task with a declared G8
  survivor therefore passed the forge and failed `make verify`: the jsoncpp
  run showed it on `jsoncpp-error-positions`, whose C++11-only survivor is
  declared in its certificate and in `docs/adapters/jsoncpp.md`.
- **The rule now.** An ablation survivor, or an empty attack set, fails the
  check as before. A breaker survivor passes only when the certificate
  already records G8 as failed, and the cell then reads `(declared)`; an
  undeclared survivor still fails. The re-run must reproduce the failure the
  certificate records, so verify still catches a task whose tests got weaker
  after packaging.
- **Why not leave it strict.** The certificate, the README's declared block
  and the forge all treat G8 as a Should gate. A verifier that applies a
  different policy than the gate it re-runs reports a disagreement between
  two parts of the factory, not a defect in the task.
