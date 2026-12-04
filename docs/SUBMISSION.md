# Submission form text

The Hack2Skill form has two free-text fields, each limited to 1,024
characters. The texts below are the ones to paste (994 and
1021 characters). Every number in them comes from an evidence file
(`evidence/summary.json`, `evidence/set/funnel.json`, `evidence/verify.json`,
`portability/jsoncpp/evidence/summary.json`).
Check the lengths again after any edit:

```bash
python3 -c "import sys; print(len(sys.stdin.read().strip()))" < brief.txt
```

## Challenge

Coding Task Factory

## Prototype Brief

```
Crucible is a coding-task factory that attacks its own tasks before shipping them. From pallets/click 8.5.1 (cf19179e) it plans 8 features from seed ideas, has an agent write each as a Harbor 0.25 task (instruction, reference patch, hidden requirement-tagged tests) and validates it. Beyond the required matrix (nop 0.0, oracle 1.0, 3 runs each), each task faces requirement ablation, AST mutation testing, a breaker agent's wrong implementations, tamper probes, a cross-task check and a blind solver that sees only the instruction. Result: 6 certified tasks across 6 subsystems and 3 change kinds; the final tests reject all 350 wrong patches (highest reward 0.99); mutation score 1.00 (1 mutant ruled equivalent); 0 manual edits; 2 rejected candidates logged with gate and reason; 1 declared optional-gate failure. Judges re-run the executable gates with Docker only (make verify: PASS, 54/54 tamper probes blocked) and rebuild every task from the recorded ledger with no model (make replay).
```

## Technology Stack being used

```
Python 3.12; Harbor 0.25.0 (task format, lint, nop/oracle, separate verifier); Docker; Git; pytest 9.2.0 with JUnit XML; Jinja2, PyYAML, Pydantic; ruff; GitHub Actions. Models: Claude Opus 5.5 (setter, breaker, judge, repair) and Claude Sonnet 5.5 (ablator, blind solver), run as Claude Code subagents via a file-queue bridge; every call recorded in a ledger keyed by its inputs' hash. Custom components: variation planner over hand-written seed ideas; two-tier gates (Docker sandbox mirroring Harbor's separate verifier, then Harbor itself); AST mutation testing; requirement ablation; breaker and blind-solver agents; hardened verifier (unprivileged test run, fail-closed reward, canary named like a feature test, test lists hidden from code under test, nine tamper probes); repair loop with a closing round; set gates for cross-task and variation; certificates; static dashboard; record/replay. Full adapters for click, zod and jsoncpp (tasks shipped from click; jsoncpp's own run certified 5). Built with Claude Code.
```

## GitHub Public Repository Link

https://github.com/vj-io/crucible

## Demo Video Link

https://youtu.be/NQZ261VZNZM (YouTube, unlisted: anyone with the link can watch, no sign-in). Same film on the project page: https://vj-io.github.io/crucible/

## Solution deck

The official 11-slide template, filled by script, exported as PDF under 5 MB.

## Before pressing Submit

- [ ] Form closes 6 December, 11:55 PM IST
- [x] `make verify` passes on the regenerated tasks (2026-12-03): every package hash matches its certificate, 9/9 tamper probes per task
- [x] `make replay` rebuilds all six packages identically from the ledger (2026-12-03)
- [x] Repository is public (2026-12-02)
- [x] `tasks/` has five or more packages, each with `certificate.json` (six)
- [x] `TECHNICAL.md` declares every model and tool
- [x] Every number in the two form fields and the README comes from `evidence/`
  (the README's blocks are checked by `python tools/sync_docs.py --check`)
- [ ] The deck's portability slide still says the zod and jsoncpp adapters
  reach the baseline stage only, with their old baseline numbers
  (`deck/build_deck.py`, outside this repository): rebuild it from
  `portability/*/evidence/summary.json` before submitting again
- [x] Video link opens signed out (2026-12-03: page, MP4, captions, dashboard and repository all served without auth; video 1920x1080, 4:12, rebuilt around real runs of make replay, make verify, Harbor nop/oracle and the canary demo); YouTube upload checked signed out through oEmbed, HTTP 200
- [x] Deck uses the official template, is a PDF, and is under 5 MB (0.68 MB)
