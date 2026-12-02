# Harbor task package specification

Checked against a real `harbor==0.25.0` install: the output of
`harbor init --task`, `harbor run --help`, `harbor lint --help`, and the
task config model in `harbor/models/task/config.py`. The complete example is
`examples/tasks/click-bytesize-type/`.

## Layout

```
tasks/<task-id>/
  instruction.md            # the only file the evaluated agent sees
  task.toml
  environment/
    Dockerfile              # the repository at the baseline commit
  solution/
    solve.sh                # applies the patch (run by the oracle agent)
    solution.patch          # the reference implementation
  tests/
    Dockerfile              # image for the separate verifier
    test.sh                 # verifier entry point
    grade.py  parser.py     # reward computation, standard library only
    test_<feature>_feature.py   # hidden feature tests, one per requirement facet
    test_<words>_feature.py     # the canary: one test that fails on purpose,
                                # named like a feature test (canary.json lists it)
    fail_to_pass.json  pass_to_pass.json  canary.json
  certificate.json          # gate results (not read by Harbor)
```

Harbor copies `solution/` to `/solution` for the oracle agent only, and
`tests/` to `/tests` for the verifier after the agent has finished. The
verifier writes `/logs/verifier/reward.txt` (or `reward.json`).

## task.toml

Use `templates/task.toml.j2`. The fields that matter:

```toml
schema_version = "1.4"
artifacts = ["/app/src"]          # what crosses from agent to verifier

[task]
name = "crucible/click-bytesize-type"   # org/name
version = "1.0.0"
description = "..."
authors = [{ name = "..." }]
keywords = ["click", "python", "feature"]

[metadata]                         # free-form in Harbor
repository = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"   # required by the guide
license = "BSD-3-Clause"
task_type = "feature"
change_kind = "new-public-api"
category = "param-types"
difficulty = "unknown"             # set by calibration, never guessed

[verifier]
timeout_sec = 600.0
environment_mode = "separate"      # the 0.25 default for new tasks
network_mode = "no-network"

[agent]
timeout_sec = 1800.0

[environment]
network_mode = "public"
build_timeout_sec = 900.0
os = "linux"
cpus = 2
memory_mb = 4096
```

Notes:

- The guide says to record the hash "in `task.toml` under `base_commit`". It
  does not say which table. `[metadata]` is the only free-form table, and an
  unknown top-level key trips the `unknown-config-field` lint rule, so it
  goes in `[metadata]`.
- `network_mode` accepts `public`, `no-network` and `allowlist`. `[agent]`
  and `[verifier]` can each override the environment's setting.
- `difficulty` stays `"unknown"` until solve rates are measured.

## Verifier mode

Harbor 0.25 can run the verifier in the agent's container (`shared`) or in
its own (`separate`). `harbor lint` flags `shared` by default
(`shared-verifier`), and new tasks default to `separate`.

Crucible uses **separate**:

- `tests/Dockerfile` builds a pristine copy of the baseline with pinned
  pytest and copies the tests to `/tests`.
- `artifacts = ["/app/src"]` tells Harbor to collect that directory from the
  agent container and re-materialise it at the same path in the verifier.
- So the agent's source is tested against tests, `conftest.py` and
  `pyproject.toml` it never had write access to. Editing or deleting tests
  cannot change the reward.

This behaviour is read from Harbor's source (`trial/artifact_handler.py`:
"Every entry is uploaded to its original source path"). It has not been run.
**Check it on day 1** with the oracle command on the worked example.

### Fallback: shared mode

If the hand-off does not work:

1. Set `environment_mode = "shared"`, remove `artifacts` and
   `tests/Dockerfile`.
2. Ship the pristine upstream `tests/` directory and `pyproject.toml` inside
   the task's `tests/` folder as `baseline_tests.tar.gz`, and have `test.sh`
   delete `/app/tests` and restore from the archive before running. Harbor
   copies `/tests` in after the agent finishes, so the agent cannot alter the
   archive.
3. Run lint with `--ignore shared-verifier` and say why in `TECHNICAL.md`.

## Dockerfiles

Both images fetch exactly one commit and install the same pinned test
dependencies:

```dockerfile
FROM python:3.12-slim-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends git less \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN git init -q . \
 && git remote add origin https://github.com/pallets/click.git \
 && git fetch -q --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
RUN pip install --no-cache-dir -e . "pytest==9.2.0"
```

- `less` is needed: 24 upstream pager tests fail without it.
- A shallow fetch of one SHA gives the agent no later upstream history.
- `tests/Dockerfile` adds `COPY . /tests/`. The environment Dockerfile must
  not copy anything from `tests/` or `solution/` (`agent-image-test-leak`).
- click sets `filterwarnings = ["error"]`, so an unpinned dependency that
  starts emitting a warning breaks the suite. Pin everything.

## Lint

`harbor lint <task>` must report nothing. The default rules that bite:

| Rule | Avoid it by |
| --- | --- |
| `invalid-task-files` | A non-empty `instruction.md` |
| `unknown-config-field` | Only schema fields outside `[metadata]` |
| `shared-verifier` | `environment_mode = "separate"` |
| `unpinned-python-dependency` | `pkg==x.y.z` in every `pip install` |
| `verifier-runtime-install` | Installing pytest in `tests/Dockerfile`, not in `test.sh` |
| `verifier-network-download` | No `curl`, `wget` or `git clone` in `test.sh` |
| `agent-image-test-leak` | No `COPY` of tests or solution into the environment image |

`harbor lint --select ALL` adds two that the worked example still trips.
Fix both on day 1:

- `unpinned-image`: pin `FROM` by digest. Get it with
  `docker buildx imagetools inspect python:3.12-slim-bookworm`.
- `root-agent`: set `[agent] user = "<non-root>"` and create that user in
  the environment Dockerfile with write access to `/app`. Then confirm the
  oracle run still works, because `solve.sh` runs as that user too.

## The verifier

`tests/test.sh`:

1. writes `0.0` to `reward.txt` first, so any crash leaves a zero;
2. copies the hidden tests and the canary next to the upstream suite;
3. closes the tests directory (with the lists) to `nobody`, then runs pytest
   as `nobody`, which cannot write to the reward directory;
4. kills every process `nobody` left behind, then copies the JUnit report;
5. runs `grade.py` as root in a new process that never imports the project.

`grade.py` returns 0.0 if any canary test is not reported as failed, 0.0 if any
pass-to-pass test did not pass, and otherwise the share of fail-to-pass
tests that passed. It also writes `grade.json` with the failing ids.

Test ids are `"<junit classname>::<junit name>"`, for example
`tests.test_basic::test_basic_functionality`. The lists and the grader use
the same parser, so the ids only need to agree with each other.

## Feature tests

- One test per requirement facet, named `test_r<N>_<what>`. The reward is
  then the share of specified behaviour that works, and a failing test
  points at one requirement.
- Each test checks its own requirement and as little else as possible. In
  the example, only the R6 test checks the exact error text.
- A test that covers many inputs loops over them and reports all failures
  in one assertion message, not through `parametrize`. That keeps one test
  id per facet.
- Tests use only the public behaviour the instruction describes. No private
  names, no checks on how the solution is structured.
- No network, clock, random or filesystem dependence outside `tmp_path`.

## Conformance checklist

- [ ] `harbor lint` reports nothing; `--select ALL` reports nothing
- [ ] `base_commit` is 40 hex characters and equals the Dockerfile's SHA
- [ ] `repository` and `license` present in `[metadata]`
- [ ] `.sh` files have LF endings and the executable bit
- [ ] every fail-to-pass test fails at the baseline with an assertion or
      attribute error, not a collection error
- [ ] `nop`: reward 0.0, `regression_ok` true in `grade.json`, three runs
- [ ] `oracle`: reward 1.0, three runs
- [ ] the instruction names every public name the tests use
- [ ] the instruction contains no code from the patch and no file or line
      hints
- [ ] nothing from `tests/` or `solution/` is in the environment image
