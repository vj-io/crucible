# Submission form text

The Hack2Skill form has two free-text fields, each limited to 1,024
characters. The texts below are the ones to paste (920 and
878 characters). Every number in them comes from `evidence/`
(`evidence/summary.json`, `evidence/set/funnel.json`, `evidence/verify.json`).
Check the lengths again after any edit:

```bash
python3 -c "import sys; print(len(sys.stdin.read().strip()))" < brief.txt
```

## Challenge

Coding Task Factory

## Prototype Brief

```
Crucible is a coding-task factory that attacks its own tasks before shipping them. From pallets/click 8.5.1 (cf19179e) one command plans 8 varied features, writes each as a Harbor 0.25 task (instruction, reference patch, hidden requirement-tagged tests) and validates it. Beyond the required matrix (nop 0.0, oracle 1.0, 3 runs each), every task must survive requirement ablation, AST mutation testing, a breaker agent's wrong implementations, tamper probes and a cross-task check, and a blind solver works from the instruction alone. Result: 6 certified tasks across 6 subsystems and 3 change kinds; 350 wrong patches tried, none scoring 1.0 (highest 0.99); mutation score 1.00; 36/36 tamper probes blocked; 0 manual edits. 2 rejected candidates are logged with the gate and reason. Judges re-run every gate with Docker only (make verify) and rebuild the tasks from a recorded ledger without model access (make replay).
```

## Technology Stack being used

```
Python 3.12; Harbor 0.25.0 (task format, lint, nop/oracle runs, separate verifier); Docker; Git; pytest 9.2.0 with JUnit XML; Jinja2, PyYAML, Pydantic; ruff. Models: Claude Opus 5.5 (setter, breaker, judge, repair) and Claude Sonnet 5.5 (ablator, blind solver), run as Claude Code subagents through a file-queue bridge; every call recorded in a ledger keyed by a hash of its inputs. Custom components: seeded variation planner; two-tier gates (Docker sandbox mirroring Harbor's separate verifier, then Harbor as ground truth); AST mutation testing; requirement ablation; breaker and blind-solver agents; hardened verifier (unprivileged test run, fail-closed reward, tamper canary); closing repair round; set gates for cross-task and variation; certificates; static Transit Map dashboard; record/replay. Adapters: click (full), zod and jsoncpp (baseline). Built with Claude Code.
```

## GitHub Public Repository Link

https://github.com/vj-io/crucible

## Demo Video Link

https://vj-io.github.io/crucible/ (GitHub Pages; plays without signing in)

## Solution deck

The official 11-slide template, filled by script, exported as PDF under 5 MB.

## Before pressing Submit

- [ ] Form closes 6 December, 11:55 PM IST
- [x] `make verify` passes from a clean clone (checked 2026-12-02)
- [x] Repository is public (2026-12-02)
- [x] `tasks/` has five or more packages, each with `certificate.json` (six)
- [x] `TECHNICAL.md` declares every model and tool
- [x] Every number in the brief, README and deck matches `evidence/`
- [x] Video link opens signed out (2026-12-02: page, MP4, dashboard and repo all HTTP 200 without auth; video plays 1920x1080, 3:01)
- [x] Deck uses the official template, is a PDF, and is under 5 MB
