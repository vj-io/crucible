# Submission form text

> A record of the text filed on 6 December 2026, kept as filed. Later
> results, such as the model comparisons of 17 and 18 December, are in the
> [README](../README.md).

The Hack2Skill form has two free-text fields, each limited to 1,024
characters. The texts below were submitted in attempt 2 on 6 December 2026
(1,015 characters each). Zod replay and verification were pending at submission;
both completed later that day, as recorded in the repository evidence. Every number in them comes from an evidence file
(`evidence/summary.json`, `evidence/set/funnel.json`, `evidence/verify.json`,
`portability/jsoncpp/evidence/summary.json`,
`portability/zod/evidence/summary.json`).
Check the lengths again after any edit:

```bash
python3 -c "import sys; print(len(sys.stdin.read().strip()))" < brief.txt
```

## Challenge

Coding Task Factory

## Prototype Brief

```
Crucible is a coding-task factory that attacks its own tasks before shipping them. From pallets/click 8.5.1 (cf19179e) it plans 8 features, has an agent write each as a Harbor 0.25 task (instruction, reference patch, hidden tagged tests) and validates it. Beyond the required matrix (nop 0.0, oracle 1.0, 3 runs each), each task faces requirement ablation, AST mutation testing, a breaker's wrong implementations, tamper probes, a cross-task check and a blind solver that sees only the instruction. Result: 6 certified tasks across 6 subsystems and 3 change kinds; the final tests reject all 350 wrong patches; mutation score 1.00; 0 manual edits; 2 rejections logged with gate and reason. Measured difficulty: Haiku and Sonnet each solve 17 of 18 blind attempts (all six easy). The same gates certify 6 jsoncpp (C++) and 4 zod (TypeScript) tasks. Click verification passes with Docker only (54/54 tamper probes blocked); all six packages replay identically from the ledger with no model. Zod replay/verify pending.
```

## Technology Stack being used

```
Python 3.12; Harbor 0.25.0 (task format, lint, nop/oracle, separate verifier); Docker; Git; pytest 9.2.0 (JUnit XML), vitest, CMake/ctest; Jinja2, PyYAML, Pydantic; ruff; GitHub Actions. Models: Claude Opus 5.5 (setter, breaker, judge, repair), Claude Sonnet 5.5 (ablator, blind solver) and Haiku 5.5 with Sonnet for difficulty calibration, run as Claude Code subagents via a file-queue bridge; every call recorded in a ledger keyed by its inputs' hash. Custom components: variation planner over seed ideas; two-tier gates (Docker sandbox mirroring Harbor's separate verifier, then Harbor itself); AST mutation testing; requirement ablation; breaker and blind-solver agents; hardened verifier (unprivileged test run, fail-closed reward, disguised canary, hidden test lists, nine tamper probes); repair loop with a closing round; cross-task and variation set gates; calibration; certificates; dashboard; record/replay. Full adapters for click, zod and jsoncpp (submitted tasks from click). Claude Code; Codex checks.
```

## GitHub Public Repository Link

https://github.com/vj-io/crucible

## Demo Video Link

https://youtu.be/vlEofkAmQ5w (YouTube, unlisted: anyone with the link can watch, no sign-in; 2:49). Same film on the project page: https://vj-io.github.io/crucible/

## Solution deck

The official 11-slide template, filled by script, exported as PDF under 5 MB.

## Before pressing Submit

- [x] Attempt 2 submitted through Brave on 6 December, approximately 07:43 IST;
  saved fields checked after reload and dashboard showed Submitted.
- Form closes 6 December, 11:55 PM IST
- [x] `make verify` passes on the regenerated tasks (2026-12-03): every package hash matches its certificate, 9/9 tamper probes per task
- [x] `make replay` rebuilds all six packages identically from the ledger (2026-12-03)
- [x] Repository is public (2026-12-02)
- [x] `tasks/` has five or more packages, each with `certificate.json` (six)
- [x] `TECHNICAL.md` declares every model and tool
- [x] Every number in the two form fields and the README comes from `evidence/`
  (the README's blocks are checked by `python tools/sync_docs.py --check`)
- [x] The deck's architecture slide reads each repository's own
  `evidence/summary.json` (click 6 of 8, zod 4 of 8, jsoncpp 6 of 8) and its
  criteria slide uses the five judging criteria (rebuilt 2026-12-05)
- [x] New video is 1920x1080, 2:49; YouTube oEmbed returned HTTP 200 on
  6 December. Updated project page and portability dashboards checked live.
- [x] Deck uses the official template, is a PDF, and is under 5 MB (0.68 MB)
