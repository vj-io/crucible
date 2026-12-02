# Instructions for the coding agent

You are building Crucible, a coding-task factory, from the specification in
this repository. Read `docs/spec/GOAL.md`, `docs/OFFICIAL_REQUIREMENTS.md` and
`docs/IMPLEMENTATION_PLAN.md` before writing code. Build in the order the
plan gives, and run each phase's acceptance test before starting the next.

## Fixed facts. Do not change these.

- Repository: `https://github.com/pallets/click`
- Baseline commit: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (tag `8.5.1`)
- Harbor: `harbor==0.25.*`. Versions 0.26 and 0.27 exist. Do not upgrade.
- Task config: `schema_version = "1.4"`, as in `templates/task.toml.j2`.
- Reward: 0.0 if any pass-to-pass test fails, otherwise the share of
  fail-to-pass tests that pass.

## Rules

1. **No hand edits to generated tasks.** Everything under `tasks/` is
   written by the pipeline. If a task is wrong, fix the pipeline or the
   prompt and regenerate. If a human edit is ever unavoidable, record it in
   the task's `certificate.json` under `provenance.human_edits` with a
   reason. The judges weigh automated reliability above corrected output.
2. **Never weaken a gate to make a task pass.** A task that fails a gate
   goes to the repair loop (two rounds at most) and is then rejected and
   logged in `rejected/` with the gate and the reason. Rejections are
   evidence: keep them.
3. **Evidence or it did not happen.** Every number in the README, deck or
   dashboard must be computed from a file under `evidence/`. Do not write a
   metric by hand.
4. **Reuse the tested parts.** `templates/tests/test.sh`, `grade.py`,
   `parser.py`, `tools/local_gate.py` and `tools/make_test_lists.py` are
   already tested. Move their logic into the package, keep their behaviour,
   and keep `examples/tasks/click-bytesize-type` passing as a regression
   test for the gates.
5. **Untrusted code never runs as root in a gate.** Generated solutions,
   breaker patches and probes are untrusted. Gate code must not import the
   project under test in its own process. `tools/local_gate.py` shows the
   pattern (`importlib.util.find_spec`, a subprocess, an unprivileged user).
6. **The solver must not see the tests or the solution.** The blind solver
   works in a directory that contains only the baseline checkout and
   `instruction.md`.
7. **Record every model call.** Each agent call goes through the ledger
   (`docs/ARCHITECTURE.md`), keyed by a hash of its inputs. `make replay`
   depends on it.
8. **Keys stay in environment variables.** Never write a key to a file, a
   log, the ledger or a task package.
9. **LF line endings, executable bits on `.sh`.** CRLF in `test.sh` or
   `solve.sh` makes Harbor report a missing reward file.
10. **Keep everything repository-specific inside the adapter.** No `click`,
    `pytest` or `src/` literals outside `crucible/adapters/`.

## Commands

```bash
make setup        # venv, harbor==0.25.*, clone the repo at the pinned commit
make example      # pre-gate on the worked example (must stay green)
make baseline     # build the base image, run the suite 3 times, save lists
make forge        # propose, implement, gate, repair: writes work/ and rejected/
make package      # write Harbor task packages to tasks/
make harbor       # harbor lint, then nop and oracle 3 times per task
make calibrate    # agent solve rates per task and model (optional)
make report       # certificates, funnel, variation matrix, dashboard
make all          # everything above, in order
make verify       # re-run the executable gates on tasks/ with Docker only, no API keys
make replay       # regenerate tasks/ from the ledger, no model calls
```

## When something is unclear

Check `docs/OFFICIAL_REQUIREMENTS.md` first: it quotes the official guide.
If the guide does not settle it, choose the stricter reading, write the
decision and the reason in `docs/DECISIONS.md`, and continue.

## Style

- Python 3.12, standard library first. Allowed dependencies: `jinja2`,
  `pyyaml`, `pydantic`. Ask before adding another.
- Type hints on public functions. `ruff check` and `ruff format` clean.
- Every gate is a function that returns a `GateResult` (see
  `docs/ARCHITECTURE.md`). Gates do not print and do not raise for an
  expected failure.
- Comments explain why. Do not narrate the change history in comments.
