# Official requirements

Read on 1 December 2026 from four official sources: the participant guide
(Google Doc, one tab), the submission deck template (Google Slides, 11
slides), the Hack2Skill event page and team dashboard, and the recorded
explainer session of 19 November 2026 (YouTube auto-captions, so quotes from
it may have small transcription errors).

Where this file and anything else in the kit disagree, this file wins.
Re-read the guide once before submitting, in case it has changed.

## Track 1: Coding Task Factory

| Rule | Source |
| --- | --- |
| Build an automated task factory pipeline, not hand-crafted tasks. It reads a supplied repository and produces feature-development task packages. | Guide |
| Tasks are new features or changes to existing behaviour. **Bug-fix tasks are out of scope.** | Guide |
| Tasks cannot start from a modified repository. Each starts from a real commit where all existing tests pass. | Guide |
| The factory must produce **5 distinct, substantively different tasks from a single repository**. They must differ in behaviour, rules or interactions. Rewording or renaming is not variation. | Guide |
| Choose **exactly one** of `pallets/click`, `colinhacks/zod`, `open-source-parsers/jsoncpp`. No other repositories. | Guide |
| Pick a real, recent, stable commit; a release tag is ideal. The repository must build and pass its tests there. | Guide |
| Record the full 40-character hash in `task.toml` under `base_commit`. | Guide |
| **Generated features must not exist upstream.** | Guide |
| The pipeline may be written in any language (Python suggested). Each task must run with the repository's own language, dependencies and test runner. | Guide |
| Harbor 0.25.x: `pip install "harbor==0.25.*"`. Docker must be running. | Guide |
| Model keys stay in environment variables. | Guide |

Development commands the guide lists: click uses `pip install -e .` and
`pytest`; zod uses `pnpm install && pnpm build` and `vitest`; jsoncpp uses
CMake and `ctest`.

## Task package

Each task is one folder with five parts (guide):

- `instruction.md`: the complete requirement. It is the only file the
  evaluated AI system sees.
- `solution/`: the reference implementation, as a code patch.
- `tests/`: new feature tests, the list of existing regression tests, and
  the test runner, including SWE-bench-style `tests/fail_to_pass.json` and
  `tests/pass_to_pass.json`.
- `environment/`: a Dockerfile that builds the repository at the recorded
  commit.
- `task.toml`: metadata including repository details, base commit hash and
  licensing.

The guide does not supply a `test.sh`, `grade.py` or `parser.py`. Several
public entries say the organisers did; the guide does not contain them. This
kit ships its own.

## Validation matrix

```
harbor run -p <task_dir> -a nop    -k 1 -o <out_dir> --no-delete -y
harbor run -p <task_dir> -a oracle -k 1 -o <out_dir> --no-delete -y
```

- `nop` leaves the repository untouched. Expected reward **0.0**: feature
  tests fail and existing regression tests pass.
- `oracle` applies the reference implementation. Expected reward **1.0**.
- Reward: if any regression test fails, 0.0; if all feature tests pass, 1.0;
  otherwise the share of passing feature tests.
- A null reward means the environment crashed.

## Deliverables

From the guide:

1. Runnable source code: a clean repository with setup and run instructions.
2. Sample outputs: inspectable task packages tagged to their starting
   commits.
3. Validation evidence: test logs, execution metrics, failure cases and
   documented manual fixes. Mutation testing ("proving tests detect
   deliberately broken implementations") is strongly recommended.
4. Technical explanation: design decisions, core assumptions, reused
   components, model choices and task variation strategies.
5. Walkthrough demo: a video of the pipeline running end to end.

Any coding agents or models are allowed, provided all tools and models are
declared in the technical documentation.

## Submission form

Fields on the "Prototype Submissions" form (team dashboard):

| Field | Limit |
| --- | --- |
| Challenge | Choose "Coding Task Factory" |
| Prototype Brief | 1,024 characters |
| Technology Stack being used | 1,024 characters |
| GitHub Public Repository Link | Must be public; URL with `https://` |
| Demo Video Link | Required |
| Solution deck | PDF, up to 5 MB |

The form closes on **6 December 2026 at 11:55 PM IST**. The public page says
11:59 PM; use the earlier time. The deck must use the official template. The
host said in the session that the template is mandatory.

The form also shows an "AI Evaluation Score Feedback" rating widget. This
suggests submissions get an automated score. That is an inference from the
widget, not a stated rule. It is a reason to make the brief, the README and
the deck state plainly how each judging criterion is met.

## Judging

Weights from the event page, with the speaker's gloss from the session:

| Criterion | Weight | What the speaker said |
| --- | --- | --- |
| Working Implementation | 25% | "has to be working and repeatable" |
| Accuracy & Validation | 25% | "show us that your pipeline works" |
| Meaningful Variation | 20% | Two sale banners that differ only in text and colour are an acceptable variation "but not much of a meaningful variation" |
| Originality & Engineering | 15% | "different guards, checkpoints that you could do within your pipeline" |
| Practical Impact & Clarity | 15% | "how did you come up with your solution and then how did you validate" |

The guide adds: "Judges will execute submissions in a standardized Docker
environment. Automated pipeline reliability takes precedence over manual
output corrections."

Other points from the session:

- "This is not about generating the task but about the factory."
- The pipeline "has to be reusable", so they can "switch to different
  repository".
- On safety: if you see a risk, "put the guardrails that you find needed.
  That would be also a very good plus."
- The reference code may be AI-generated. "There has to be a proof" that it
  works; an agent may do the validating.
- References the speaker gave: SWE-bench, SWE-bench Verified and
  LiveCodeBench. The second and third exist to avoid models having seen the
  benchmark in training.

## Scope rules

- Teams of 1 to 4. Solo entries are accepted.
- Security-related features are allowed if they are ordinary feature
  development. Out of scope: tasks that create or exploit vulnerabilities,
  malicious code, and tests that need external network access or real
  credentials.

## Dates

| Event | Date | Source |
| --- | --- | --- |
| Submission closes | 6 Dec 2026, 11:55 PM IST | Submission form |
| Evaluation and shortlisting | 7 to 14 Dec | Dashboard roadmap |
| Results announced | 14 Dec | Dashboard roadmap |
| Mentor connect | 15 Dec | Dashboard roadmap |
| Finalist live pitch (demo day) | 20 Dec | Dashboard roadmap; the guide says finalists present live on 20 Dec |
| Finale | 23 Dec | Dashboard roadmap. The public page calls 20 Dec the Grand Finale in New Delhi. |

Prizes: ₹5 lakh, ₹3 lakh and ₹2 lakh.

## The deck template

Eleven slides. The headings are fixed:

1. Team name, problem statement, team leader name
2. Brief about the idea
3. Opportunity: how it differs from existing ideas, how it solves the
   problem, the USP
4. List of features offered by the solution
5. Process flow diagram or use-case diagram
6. Wireframes or mock diagrams (optional)
7. Architecture diagram
8. Technologies to be used
9. Estimated implementation cost (optional)
10. "Add as per the requirements of the hackathon"
11. Closing slide

`docs/spec/PITCH.md` has content for each.
