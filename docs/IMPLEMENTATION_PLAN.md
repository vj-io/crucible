# Implementation plan

> Written before the build, as the plan. Where it differs from what was
> built, [`TECHNICAL.md`](../TECHNICAL.md) describes the shipped pipeline.

Today is 1 December. The form closes on 6 December at 11:55 PM IST. Aim to
submit by the evening of 5 December and keep the 6th as a buffer.

| Day | Phases | End-of-day state |
| --- | --- | --- |
| 1 (1 Dec) | 0, 1 | Worked example passes the official Harbor commands; baseline stage done |
| 2 (2 Dec) | 2, 3 | Setter produces candidates; pre-gate, lists, ablation, mutation run on them |
| 3 (3 Dec) | 4, 5 | Breaker, tamper, second solution, judge; packaging and Harbor matrix |
| 4 (4 Dec) | 6 | Full run: five or more shipped tasks, certificates, report |
| 5 (5 Dec) | 7 | Clean-machine check, README, technical explanation, deck, video, submit |
| 6 (6 Dec) | buffer | Fixes only |

If a day slips, drop Could items first (calibration at scale, zod and
jsoncpp adapters, upstream audit), then Should items for the least
interesting candidate. Never drop a Must gate.

## Phase 0: day-1 checks (about an hour)

These close the gaps this kit could not test without Docker. Do them before
writing pipeline code. Record each result in `docs/DECISIONS.md`.

```bash
python -m venv .venv && . .venv/bin/activate
pip install "harbor==0.25.*" "pytest==9.2.0" jinja2 pyyaml pydantic ruff
harbor --version                      # expect 0.25.x
docker info > /dev/null && echo docker ok
git clone https://github.com/pallets/click.git repos/click
git -C repos/click rev-parse 8.5.1^{commit}   # expect cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

| # | Check | Command | Expect | If it fails |
| --- | --- | --- | --- | --- |
| 0.1 | Pre-gate on the example | `make example` | 9 PASS lines, exit 0 | Install `less`; check pytest is 9.2.0 |
| 0.2 | Lint | `harbor lint examples/tasks/click-bytesize-type` | No findings | Read the rule name; see `HARBOR_TASK_SPEC.md` |
| 0.3 | nop | `harbor run -p examples/tasks/click-bytesize-type -a nop -k 1 -o jobs/day1-nop --no-delete -y` | Reward 0.0; `grade.json` in the trial's verifier folder shows `regression_ok: true`, `f2p_passed: 0` | See 0.5 |
| 0.4 | oracle | Same with `-a oracle -o jobs/day1-oracle` | Reward 1.0 | See 0.5 |
| 0.5 | Separate-verifier hand-off | Read `pytest.log` and `grade.json` from 0.4 | 25 of 25 feature tests pass, so the agent's `/app/src` reached the verifier | If oracle gives 0.0 with all feature tests failing, the hand-off did not happen: apply the shared-mode fallback in `HARBOR_TASK_SPEC.md` |
| 0.6 | Privilege drop | First line of `pytest.log` from 0.3 | `pytest runs as: nobody` | If tests fail only as `nobody`, check file modes under `/app`; as a last resort remove the drop and note the weaker guarantee |
| 0.7 | Solve script path | 0.4 succeeded | `git apply /solution/solution.patch` worked | Print the working directory and `/solution` listing in `solve.sh` and adjust |
| 0.8 | Stricter lint | `harbor lint --select ALL examples/tasks/click-bytesize-type` | Two findings: `unpinned-image`, `root-agent` | Fix both in the templates (digest pin; non-root agent user), then repeat 0.3 and 0.4 |
| 0.9 | Claude CLI | `claude --help` | Find the headless flags and how to restrict tools and directories | Write them down; `agents/runner.py` is built from this |
| 0.10 | Harbor agent | `harbor agent schema claude-code` | Options and credential handling | If it needs an API key you do not have, calibrate on the host instead |

**Acceptance:** 0.1 to 0.7 pass, or the fallback is applied and they pass.
Commit the updated templates.

## Phase 1: skeleton and baseline

Build: `pyproject.toml` package layout, `config.py`, `models.py`,
`sandbox.py`, `adapters/base.py`, `adapters/click.py`, `stages/baseline.py`,
`stages/harbor.py`, `cli.py` with `baseline`.

- Move the logic of `tools/local_gate.py` into `gates/pregate.py` and
  `sandbox.py`. Keep the script as a thin wrapper.
- `crucible baseline` builds the image, runs the suite three times inside
  it, and writes `evidence/baseline/` with the stable pass list and the
  image digest.

**Acceptance:** `crucible baseline --repo click` reports 2,434 tests passing
in all three runs (the number measured outside Docker; record what the image
gives). `make example` still passes.

## Phase 2: code map, planner, setter

Build: `stages/codemap.py`, `stages/plan.py`, `agents/runner.py`,
`ledger.py`, `agents/setter.py`, `gates/novelty.py`, `gates/scope.py`.

- The code map lists public symbols per module and which test files touch
  each.
- The planner fills slots under the constraints in `TASK_TAXONOMY.md` and
  writes `work/plan.json`.
- The setter fills one slot: requirements, instruction, patch, tests.
  It works in a sandbox checkout and may run the tests there.
- Novelty and scope run before any further work on a candidate.

**Acceptance:** `crucible plan --count 8` writes eight slots that satisfy
the constraints. `crucible forge --candidate <one id>` produces a candidate
directory with all four parts, and the ledger has one entry per model call.
Run it twice in replay mode and get identical files.

## Phase 3: deterministic gates

Build: `stages/lists.py` (from `tools/make_test_lists.py`),
`gates/determinism.py`, `gates/traceability.py`, `gates/leak.py`,
`gates/ablation.py`, `gates/mutation.py`.

- Ablation asks the setter for one patch per requirement with that
  requirement removed, then scores each.
- Mutation works on the added lines only.

**Acceptance:** On the worked example: lists come out as 25 fail-to-pass and
2,434 pass-to-pass; traceability and leak pass; the mutation score is
reported with survivors listed. Break the example on purpose (delete the R7
tests) and confirm ablation and mutation fail it.

## Phase 4: adversarial gates and repair

Build: `agents/breaker.py`, `gates/breaker.py`, `gates/tamper.py` (reuse the
four probes in `examples/evidence/`, adapted through the adapter),
`agents/solver.py`, `gates/second_solution.py`, `agents/judge.py`,
`gates/judge.py`, `agents/repair.py`, the repair loop in `stages/forge`.

**Acceptance:** For one new candidate, the certificate draft shows at least
eight breaker patches with rewards, four tamper probes at 0.0, one second
solution with its reward, and judge scores. Force a survivor (remove a test)
and confirm the repair loop adds a test and the survivor then dies.

## Phase 5: packaging and Harbor

Build: `stages/package.py`, `gates/harbor_matrix.py`, `gates/cross_task.py`,
`gates/variation.py`.

- Packaging renders the templates, sets modes on scripts, generates the
  canary with a random nonce from the seed, and writes `certificate.json`.
- The Harbor matrix runs lint, then nop and oracle three times each, and
  parses rewards and `grade.json` from the job directories.

**Acceptance:** `crucible package && crucible harbor --runs 3` on two
candidates: lint clean, nop 0.0 with regression green, oracle 1.0, six runs
each, no null rewards.

## Phase 6: full run and report

Build: `stages/report.py` (certificates, funnel, variation matrix, static
dashboard), `crucible verify`, `crucible all`, replay.

Run `make all` with a plan of eight. Expect rejections; keep them.

**Acceptance:** At least five tasks in `tasks/`, each with a complete
certificate. `make verify` passes with model keys unset. `make replay` into
a temp directory gives the same package hashes. The dashboard opens from the
file system with no network.

## Phase 7: submission

1. Clone the repository on a second machine or a clean container. Follow
   the README only. `make verify` must pass.
2. Write `TECHNICAL.md`: design decisions, assumptions, reused components
   (Harbor, pytest, this kit's verifier), every model and tool used (from
   the ledger), the variation strategy, known limits, and any manual fix.
3. Fill the deck from `docs/spec/PITCH.md` using the official template. Export to
   PDF and check it is under 5 MB.
4. Record the video with `docs/spec/EVALUATION_AND_DEMO.md`.
5. Make the repository public. Scan it for secrets first.
6. Paste the form text from `docs/SUBMISSION.md` after replacing the
   bracketed numbers with your own.
7. Re-read `docs/OFFICIAL_REQUIREMENTS.md` against the live guide.
8. Submit. Then confirm the submission shows in the dashboard.

## Could items, in order of value

1. Calibration: three attempts per task for two models.
2. `crucible baseline --repo zod` and `--repo jsoncpp` passing, as
   reusability evidence. Do not ship tasks from them.
3. `crucible audit`: novelty against upstream HEAD, as a scheduled check.
4. A sixth and seventh shipped task.
