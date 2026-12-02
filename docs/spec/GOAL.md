# Goal

Build **Crucible**: a reusable, automated factory that turns a repository at
a pinned commit into Harbor 0.25 feature-development tasks, and proves each
one is solvable, strict and fair before it ships.

Submit it to the Innodata AI Hackathon, Track 1, by
**6 December 2026, 11:55 PM IST**, with five or more certified tasks
generated from `pallets/click` at `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
(release 8.5.1).

## Why this wins

The Innodata speaker said three things in the explainer session that decide
the design:

- "It's not about the task but about the factory." So the deliverable is
  the pipeline, and the tasks are its evidence.
- Originality is judged on the "guards, checkpoints" inside the pipeline. So
  the gates are the product, and each one must be visible and measured.
- The factory should be reusable when "switching to a different
  repository". So everything repository-specific sits behind one adapter.

The official guide adds: judges run submissions in a standard Docker
environment, and "automated pipeline reliability takes precedence over
manual output corrections". So there are no hand edits, and everything
replays from one command.

## The idea in one paragraph

Most task generators check two things: the tests fail before the solution
and pass after it. That shows a task is *possible*. It does not show the
tests reject wrong code, or that the instruction alone is enough to solve
it. Crucible adds an adversary. For every task, a breaker agent writes
plausible wrong implementations, an ablation step removes one requirement at
a time, tamper probes try to fake a pass, and a second solver that sees only
the instruction must produce an independent solution that also scores 1.0.
Each result is recorded in a certificate that ships with the task.

## Definition of done

1. `make all` runs the whole pipeline on click from a clean clone and writes
   at least five task packages to `tasks/`, with no manual edits.
2. For every shipped task, the two official commands give the expected
   rewards, three times each:
   `harbor run -p <task> -a nop -k 1 -o <out> --no-delete -y` gives 0.0 with
   the regression suite passing, and the same with `-a oracle` gives 1.0.
3. `harbor lint` reports nothing for every shipped task.
4. Every shipped task has a `certificate.json` with a result for every gate
   in `docs/VALIDATION_AND_QUALITY.md`.
5. `make verify` re-runs every gate on the shipped tasks with Docker only:
   no model API keys and no network beyond image builds.
6. `make replay` regenerates byte-identical task packages from the recorded
   agent outputs, with no model calls.
7. The five tasks cover at least four subsystems and all three change kinds
   in `docs/TASK_TAXONOMY.md`, and the cross-task matrix shows no solution
   passing another task's feature tests.
8. The repository has a README with setup and run instructions, a technical
   explanation, and an `evidence/` folder. The deck follows the official
   11-slide template and exports to a PDF under 5 MB. A demo video shows the
   pipeline running end to end.

## Headline numbers to report

Report only what your own run measured. The certificate and the dashboard
compute these:

- candidates proposed, rejected per gate, and shipped (the funnel)
- nop and oracle rewards over three Harbor runs per task
- mutation score, wrong-patch count, and highest wrong-patch reward per task
- tamper probes blocked
- independent second solutions that scored 1.0
- agent solve rate per task and model, if calibration ran
- wall-clock time and model cost per shipped task

## Non-goals

- Bug-fix tasks. The guide rules them out.
- Tasks from more than one repository in the submission. The guide says to
  choose exactly one. The zod and jsoncpp adapters are there to show the
  factory is reusable, and stop at the baseline stage unless time allows.
- Any feature that already exists upstream.
- Tests that need network access or credentials.
- Tasks that create or exploit vulnerabilities.
- A hosted service or a web backend. The dashboard is one static HTML file.
