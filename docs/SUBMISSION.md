# Submission form text

The form has two free-text fields, each limited to 1,024 characters. The
drafts below fit. Replace the bracketed values with numbers from your run,
then check the length again:

```bash
python3 -c "import sys; print(len(sys.stdin.read().strip()))" < brief.txt
```

The form appears to feed an automated score (see
`OFFICIAL_REQUIREMENTS.md`), so each draft states plainly how the judging
criteria are met.

## Challenge

Coding Task Factory

## Prototype Brief

```
Crucible is an automated task factory that attacks its own tasks before shipping them. From pallets/click 8.5.1 (cf19179e) one command plans varied features, writes each as a Harbor 0.25 task (instruction, reference patch, hidden tests), and validates it. Beyond the required matrix (nop 0.0, oracle 1.0, 3 runs each), every task must survive requirement ablation, mutation testing, a breaker agent's wrong implementations and tamper probes, and a second model must solve it from the instruction alone. Result: [N] certified tasks from [M] planned across [K] subsystems and 3 kinds of change; [W] wrong patches, none scoring 1.0; no manual edits. Each task ships a certificate; rejected candidates are logged with reasons. Judges can re-run all gates with Docker only (make verify) and rebuild identical tasks without model access (make replay). Repository adapters make the factory reusable.
```

## Technology Stack being used

```
Python 3.12; Harbor 0.25.x (task format, lint, nop/oracle runs, separate verifier); Docker; Git; pytest 9 with JUnit XML; Jinja2, PyYAML, Pydantic. Agents (setter, breaker, blind solver, judge, repair) run through Claude Code in headless mode: [model names from the ledger]. Custom components: variation planner; two-tier gates (host pre-gate in seconds, Harbor as ground truth); AST mutation testing; requirement-tagged tests; hardened verifier (unprivileged test run, fail-closed reward, tamper canary); record/replay ledger for model calls; static HTML dashboard. Repository adapters: click (full), zod and jsoncpp (baseline).
```

Only list the zod and jsoncpp adapters if their baseline stage ran.

## GitHub Public Repository Link

Your repository. It must be public. Before making it public, scan for
secrets and confirm the README's setup steps work from a clean clone.

## Demo Video Link

A link that plays without signing in. Test it in a private window.

## Solution deck

PDF from the official template, under 5 MB.

## Before pressing Submit

- [ ] Form closes 6 December, 11:55 PM IST
- [ ] Repository is public and `make verify` passes from a clean clone
- [ ] `tasks/` has five or more packages, each with `certificate.json`
- [ ] `TECHNICAL.md` declares every model and tool
- [ ] Every number in the brief, README and deck matches `evidence/`
- [ ] Video link opens in a private window
- [ ] Deck uses the official template, is a PDF, and is under 5 MB
