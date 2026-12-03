# Module contracts

Who owns which module, and the functions other modules call. Written before
the build was split between parallel workers, so every consumer codes
against the same names. If a contract must change, the owner changes it
here first.

Already built and tested (do not rewrite; extend only if the owner agrees):

| Module | What it gives |
| --- | --- |
| `crucible/config.py` | `load_config()`, `Config`, `Dirs(out=...)` (work/, tasks/, rejected/, evidence/, report/, ledger/), `ROOT`, `TEMPLATES`, `PROMPTS`, `ledger_mode()` |
| `crucible/models.py` | `Slot`, `Requirement`, `GateResult`, `ScenarioResult`, `Candidate`, `Certificate` |
| `crucible/workspace.py` | `Workspace(work/<id>)`: every path of a candidate, `load()/save()`, `write_gate_details()` |
| `crucible/verifier.py` | `assemble_tests_dir(adapter, dest, feature_tests, nonce, f2p, p2p, canary)`, `parse_junit`, `status_digest`, `canary_nonce(seed, id)`, `canary_file_name`, `write_lf` |
| `crucible/sandbox.py` | `Scenario(name, patch, settle, want_statuses, quick_cmd, timeout, patch_name)`, `run_scenario(adapter, tests_dir, sc)`, `run_many(adapter, tests_dir, scenarios, workers)`, `build_image(adapter)`, `image_tag(adapter)` |
| `crucible/adapters/base.py` | `RepoAdapter` protocol (every member in `docs/ADAPTERS.md`), `CodeMap`, `Mutant`, `Subsystem`, `DockerContext`, `init_git` |
| `crucible/adapters/click.py` | `ClickAdapter`: every `RepoAdapter` member; `code_map` and `mutate` delegate to the two modules below, the language hooks to `python_lang.py` |
| `crucible/adapters/__init__.py` | `get_adapter(name)` |

## How a patch is scored

`run_many(adapter, ws.tests, [Scenario(...)])` returns one `ScenarioResult`
per scenario, in order. A scenario is a fresh container with the network
off. The patch (a unified diff against the baseline commit) is applied to a
copy of the checkout and only `adapter.artifact_paths` are copied back, as in
Harbor's separate verifier. Then the task's own `tests/test.sh` runs.

- `reward is None`: patch did not apply (`applied=False`), timed out
  (`timed_out=True`), the verifier crashed, or the quick pass passed.
- `quick_cmd`: for mutants. The hidden feature tests run instead of
  `test.sh`: if they fail the mutant is killed (`reward=0.0`, reason says
  "quick pass"); if they pass, the scenario ends there and G7 runs the
  mutant again through the full verifier, in a scenario of its own with the
  default timeout. Build it from the adapter, never with a literal outside
  `crucible/adapters/`.
- Six containers in parallel is the default; Docker is shared by everyone,
  so never start more than 6 at once from one process.

## Gate signature

Every gate is a function returning `GateResult`. It never prints and never
raises for an expected failure. Full rows go to
`ws.write_gate_details(key, rows)` and the path into `details_path`.
`metrics` holds only scalars. Group and priority come from
`docs/VALIDATION_AND_QUALITY.md`.

Gate keys (file names under `work/<id>/gates/` and the `gate` field):

| Key | `gate` | Owner | Signature |
| --- | --- | --- | --- |
| `novelty` | `G13 novelty` | gates worker | `run(adapter, cand, ws) -> GateResult` (baseline checkout and `repos/<name>` at upstream HEAD) |
| `scope` | `G14 scope` | gates worker | `run(adapter, cand, ws, cfg) -> GateResult` |
| `lists` | `G1 fail-to-pass`, `G2 regression`, `G3 determinism` | infra worker | `derive_lists(adapter, ws, cand, runs) -> list[GateResult]`; writes the three list files into `ws.tests` |
| `pregate` | `G4 oracle` (+ nop checks) | infra worker | `run(adapter, ws, cand, runs) -> list[GateResult]` |
| `traceability` | `G10 traceability` | gates worker | `run(cand, ws) -> GateResult` |
| `leak` | `G11 leak` | gates worker | `run(cand, ws, max_chars) -> GateResult` |
| `ablation` | `G6 ablation` | gates worker | `run(adapter, ws, cand) -> GateResult`; reads `ws.attacks("ablation")` |
| `mutation` | `G7 mutation` | gates worker | `run(adapter, ws, cand, cfg) -> GateResult`; writes `ws.attacks("mutants")` |
| `breaker` | `G8 breaker` | gates worker | `run(adapter, ws, cand, min_patches) -> GateResult`; reads `ws.attacks("breaker")` |
| `tamper` | `G9 tamper` | infra worker | `run(adapter, ws, cand, settle) -> GateResult`; writes `ws.attacks("tamper")` |
| `second_solution` | `G5 second solution` | gates worker | `run(adapter, ws, cand) -> GateResult`; reads `ws.attacks("solver")` |
| `judge` | `G12 judge` | gates worker | `run(ws, cand, min_score) -> GateResult`; reads `ws.judge_file` |
| `harbor_lint` / `harbor_matrix` | `G17 lint`, `G18 matrix` | infra worker | on a packaged task dir, see below |
| `cross_task` | `G15 cross-task` | gates worker | `run(adapter, workspaces) -> GateResult` (set level; writes `evidence/set/cross_task.json`) |
| `variation` | `G16 variation` | gates worker | `run(cands, workspaces, cfg) -> GateResult` (set level; writes `evidence/set/variation.json`) |

Strict gates (ablation, mutation, breaker) put the survivors in their
details file as a list under `"survivors"`, each with `name`, `violates`
(requirement id or null), `reward` and `description`. The repair agent
reads that list.

## Attack directories

Each `ws.attacks(kind)` holds `*.patch` files (unified diffs against the
baseline, each a complete implementation: the reference with one fault, not
a diff on top of the reference) and a `manifest.json`:

```json
{"<patch stem>": {"violates": "R5", "description": "one line", "origin": "breaker|ablation|mutation|tamper|solver"}}
```

## Agents and the ledger (agents worker)

`crucible/ledger.py`: `call(agent, model, prompt, inputs, run) -> dict`.
Key = sha256 of agent, model, prompt text and canonical-JSON inputs. Record
mode runs `run()` and stores `ledger/<key>.json`; replay mode reads it and a
missing key raises. Outputs are dicts: `{"text": ..., "files": {relpath:
content}, "usage": {...}}`.

`crucible/agents/runner.py` is the only module that starts the `claude` CLI.
Every agent module (`setter`, `ablator`, `breaker`, `solver`, `judge`,
`repair`) returns files written into the candidate workspace, through the
ledger.

## Stages and CLI

| Module | Owner | Entry point |
| --- | --- | --- |
| `stages/baseline.py` | infra | `run(adapter, dirs, runs=3) -> dict`; writes `evidence/baseline/` |
| `stages/codemap.py`, `adapters/click_codemap.py` | agents | `build_code_map(checkout, subsystems) -> CodeMap` |
| `stages/plan.py` | agents | `plan(adapter, cfg, count) -> list[Slot]`; writes `work/plan.json` |
| `stages/forge.py` | agents | `forge(adapter, cfg, dirs, only=None)`; runs setter, gates, attacks, repair loop; writes `work/<id>/` and `rejected/<id>/reason.json` |
| `stages/lists.py` | infra | see gates |
| `stages/package.py` | infra | `package(adapter, cfg, dirs, ids=None)`; writes `tasks/<id>/` incl. `certificate.json` |
| `stages/harbor.py` | infra | `run(dirs, task_ids, runs)`; writes `evidence/<task>/harbor/` |
| `stages/report.py` | report | `report(dirs)`; certificates' harbor section, funnel, variation, ledger index, `report/index.html` |
| `stages/verify.py` | report | `verify(dirs)`; re-runs every gate on `tasks/` with Docker only, prints the table |
| `cli.py` | agents | `crucible <stage>` for every Makefile target |
