# Crucible starter kit

**Crucible** is a coding-task factory for the Innodata AI Hackathon, Track 1
(Coding Task Factory). It reads a repository at a pinned commit and produces
Harbor 0.25 feature-development tasks. A task ships only after the factory
has tried, and failed, to break it.

This kit is what you hand to Claude Code to build the factory. It contains
the specification, a build plan, and the parts that have already been built
and tested: the verifier, a Docker-free pre-gate, and one complete worked
task.

Submission closes **6 December 2026, 11:55 PM IST**.

## Start here

1. Read `GOAL.md` (one page) and `docs/OFFICIAL_REQUIREMENTS.md`.
2. Do the day-1 checks in `docs/IMPLEMENTATION_PLAN.md` (about an hour).
   They cover everything this kit could not verify without Docker.
3. Open Claude Code in an empty repository, copy this kit into it, and paste
   `KICKOFF_PROMPT.md`.

## What is in the kit

| Path | What it is |
| --- | --- |
| `GOAL.md` | Goal, definition of done, non-goals |
| `CLAUDE.md` | Standing rules for the coding agent |
| `KICKOFF_PROMPT.md` | The prompt to paste into Claude Code |
| `docs/OFFICIAL_REQUIREMENTS.md` | Every rule from the official guide, form and explainer session |
| `docs/PRD.md` | Product requirements |
| `docs/ARCHITECTURE.md` | Pipeline stages, modules, data model, CLI |
| `docs/HARBOR_TASK_SPEC.md` | Task package format, checked against Harbor 0.25.0 |
| `docs/TASK_TAXONOMY.md` | The variation design space and seed feature ideas |
| `docs/VALIDATION_AND_QUALITY.md` | Every gate, its threshold, and what it proves |
| `docs/IMPLEMENTATION_PLAN.md` | Day-by-day build plan with acceptance tests |
| `docs/EVALUATION_AND_DEMO.md` | Evidence to collect, demo script, video script |
| `docs/PITCH.md` | Content for the 11 slides of the mandatory deck template |
| `docs/SUBMISSION.md` | Paste-ready text for the submission form |
| `docs/RESEARCH_NOTES.md` | Competing entries and related work |
| `config/crucible.yaml` | Pipeline configuration |
| `prompts/` | Prompts for the setter, breaker, solver, judge and repair agents |
| `templates/` | Task package templates (Dockerfiles, `task.toml`, verifier) |
| `tools/local_gate.py` | Docker-free pre-gate: runs a task's own verifier in seconds |
| `tools/make_test_lists.py` | Derives `fail_to_pass.json` and `pass_to_pass.json` |
| `examples/tasks/click-bytesize-type/` | A complete Harbor task (the worked example) |
| `examples/evidence/click-bytesize-type/` | Gate results, 25 wrong patches, 4 tamper probes |

## What has been verified, and what has not

Verified in a Linux sandbox (Python 3.12.3, pytest 9.2.0, harbor 0.25.0),
without Docker:

- `pallets/click` tag `8.5.1` is commit
  `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`. Its test suite passes 2,434
  tests three times in a row when `less` is installed. Without `less`, 24
  pager tests fail.
- The `task.toml` layout and CLI flags in this kit come from a real
  `harbor==0.25.0` install (`harbor init`, `harbor run --help`, the task
  config model).
- `harbor lint examples/tasks/click-bytesize-type` reports nothing with the
  default rules.
- The worked example passes all nine checks of `tools/local_gate.py`. See
  `examples/evidence/click-bytesize-type/README.md` for the numbers.

**Not verified**, because the sandbox had no Docker:

- `harbor run` with the `nop` and `oracle` agents on the worked example.
- The separate-verifier hand-off: that Harbor copies `/app/src` from the
  agent container to the same path in the verifier container.
- That `runuser -u nobody` behaves in `python:3.12-slim-bookworm` as it did
  in the sandbox.
- Anything about `claude-code` as a Harbor agent, or the `claude` CLI flags.

The day-1 checks exist to close these gaps before any pipeline code is
written. If a check fails, `docs/HARBOR_TASK_SPEC.md` gives the fallback.

## Reproduce the worked example's evidence

```bash
git clone https://github.com/pallets/click.git repos/click
python -m venv .venv && .venv/bin/pip install "pytest==9.2.0"
sudo apt-get install -y less          # 24 upstream tests need it

.venv/bin/python tools/local_gate.py \
  --task examples/tasks/click-bytesize-type \
  --repo repos/click --python "$PWD/.venv/bin/python" \
  --patches examples/evidence/click-bytesize-type/wrong_patches \
  --tamper  examples/evidence/click-bytesize-type/tamper_probes
```

It prints one line per scenario and nine PASS/FAIL checks, and exits 0 only
if all nine pass. It takes about four minutes (33 full-suite runs).
