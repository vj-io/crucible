# The repository adapter contract

Everything Crucible knows about one repository lives in one adapter:
`crucible/adapters/<name>.py`, a block under `repos:` in
`config/crucible.yaml`, and, where the shared files do not fit, its own
templates in `templates/<name>/` and prompts in `prompts/<name>/`. The core
(`crucible/` outside `adapters/`, `tools/`, `templates/`, `prompts/`) names
no project, language, test runner or source layout (CLAUDE.md rule 10).

The protocol is `RepoAdapter` in `crucible/adapters/base.py`. This file
says, for every member, what it must return, who calls it, what click does,
and what a new repository must provide. `get_adapter(name)` in
`crucible/adapters/__init__.py` maps a name to its class.

## How to read this file

- **Called by** lists every caller outside `crucible/adapters/`, as
  `file:function`. A member nobody calls would be dead; there is none.
- **Click** is the shipped behaviour. It must not change: any text that
  reaches a click prompt, ledger key, task package or certificate is
  byte-identical to the base commit `f879449`.
- **New repository** is what zod (TypeScript, pnpm, vitest) and jsoncpp
  (C++, CMake, ctest) must supply.
- **Stub**: `BaselineOnlyAdapter` (`crucible/adapters/baseline_only.py`)
  implements the members the baseline stage needs. Every other member raises
  `NotImplementedError("baseline stage only")`. Overriding all of them is the
  definition of done for a full adapter; `tests_crucible/test_adapter_hooks.py`
  lists them (`BASELINE` is the set that must not raise). zod and jsoncpp
  are both full adapters now: `ZodAdapter` does not derive from the stub, and
  `JsoncppAdapter` derives from it only to reuse the baseline-stage members
  and overrides every other one. The hook tests count an adapter as full
  when it inherits no later-stage member from the stub, check every full
  adapter for every member and signature, and run the stub tests on
  `BaselineOnlyAdapter` itself and on any adapter that still inherits a stub.

Signatures are frozen. An adapter's methods must keep the parameter names of
the protocol (the hook tests compare `inspect.signature`).

## Where things run

| Place | What runs there | Members it uses |
| --- | --- | --- |
| Host, pipeline process | gates that read text: scope, leak, traceability, novelty, variation, lists classification | the text hooks (`test_names`, `foreign_imports`, ...) |
| Host, agent workdir | editing agents (setter, solver, repair, breaker, ablator) and their `./crucible-test` helper | `git_checkout`, `host_env`, `host_test_argv`, `container_test_command`, `test_dir`, `feature_test_glob` |
| Host, setter preflight | one full-suite run to list tests already failing on this host | `checkout`, `test_command`, `host_env`, `parse_results` |
| Verifier container (sandbox) | every scenario of every executable gate: nop, oracle, wrong patches, tamper probes, mutants | image from `tests/Dockerfile.j2`; `artifact_paths`, `app_dir`, `test_dir`, `feature_test_glob`, `quick_test_command`, `runner_log`, `parse_results`; the task's own `tests/test.sh` |
| Harbor | the shipped package: agent image, separate verifier image, `test.sh` | rendered templates, `artifact_paths` |

The verifier container is `crucible-<name>-verifier:<base_commit[:12]>`,
built by `crucible.sandbox.build_image(adapter)` from `tests/Dockerfile.j2`
with every `COPY` line removed (the sandbox streams the tests in). The
baseline stage builds it first; any sandbox run rebuilds it only when the
rendered Dockerfile text changed.

## Facts (attributes)

An attribute may be a class attribute, an instance attribute set in
`__init__`, or a property. On a baseline-only adapter the attributes up to
`runner_log` must not raise; the ones marked "stub raises" do.

### `name: str`
- **Must be**: the repository's short name, the key under `repos:` and the
  `get_adapter` key. No `-`: a candidate id is `<name>-<slug>` and gates
  recover the adapter with `cand.id.split("-", 1)[0]`.
- **Called by**: `stages/forge.py` (candidate ids), `sandbox.py:image_tag`,
  `agents/setter.py` (ledger input `repo`, `ledger/host/<name>.json`),
  `stages/package.py:render_task_toml` (keywords, tags), `stages/baseline.py`
  (evidence folder `baseline-<name>` unless it is the configured `repo`),
  `stages/plan.py`.
- **Click**: `"click"`.

### `language: str`
- **Must be**: a lower-case language word for `task.toml`.
- **Called by**: `stages/package.py:render_task_toml` (`language`,
  `keywords`, `tags`).
- **Click**: `"python"`. zod: `"typescript"`; jsoncpp: `"cpp"`.

### `repo_url: str`, `license: str`, `base_commit: str`, `base_version: str`
- **Must be**: from the config block (`url`, `license` SPDX id,
  `base_commit` full hash, `base_version` the tag or version at that
  commit).
- **Called by**: `base_commit` is an input of every agent's ledger key, the
  image tag, the default ref of `_scoring.git_grep`, `traceability` (names
  defined at the baseline), `novelty` and `forge` (the baseline ref).
  `repo_url`, `license`, `base_version` go into `task.toml`; `repo_url` and
  `base_commit` into both Dockerfiles; `base_version` into the setter
  prompt. `report.py` reads the URL and commit from the config block, not
  the adapter.
- **Click**: config values; `license` falls back to `BSD-3-Clause`.

### `source_dirs: list[str]`
- **Must be**: the directories, relative to the repository root, whose
  files a solution may change.
- **Called by**: `agents/setter.py:run` (prompt value `container_source`:
  `` `{app_dir}/{d}` `` per entry). Everything else goes through
  `source_pathspecs()`.
- **Click**: `["src/click"]`.

### `artifact_paths: list[str]`
- **Must be**: absolute paths under `app_dir` that Harbor copies from the
  agent's container into the separate verifier container. Every file a
  solution may change must be under one of them. **Nothing the verifier
  trusts may be under them**: no test files, no test-runner configuration,
  no build configuration the tests read. The verifier must see the
  pristine copies of those, or an agent could rewrite them.
- **Called by**: `stages/package.py:render_task_toml` (`artifacts = [...]`
  in `task.toml`), `sandbox.py:_run_scenario` (env `ARTIFACTS`, the paths
  joined with one space; the container script replaces each with the
  patched copy). No path may contain a space.
- **Click**: `["/app/src"]` (tests, `conftest.py` and `pyproject.toml` stay
  pristine).
- **New repository**: zod's config has `[/app/packages]`, which holds the
  upstream tests and vitest configs as well as the source: narrow it to the
  source directories. jsoncpp's has `[/app/src]`, which holds
  `src/test_lib_json` but not `include/`: use `/app/src/lib_json` and
  `/app/include` (or whatever `source_dirs` becomes).

### `app_dir: str`
- **Must be**: the checkout's path inside both images.
- **Called by**: setter prompt (`app_dir`, `container_source`),
  `sandbox.py` (env `APP_DIR`).
- **Click**: `"/app"` (every adapter so far).

### `test_dir: str`
- **Must be**: the directory, relative to the repository root, where hidden
  feature test files (and the canary) go in a checkout, so the suite runner
  collects them.
- **Called by**: setter, breaker and repair prompts (`test_dir`);
  `agents/workdir.py:new_test_files` (the setter's new test file is an
  untracked file under it); `agents/workdir.py:prepare_checkout` (writes
  the hidden tests there for the agents that get them); `sandbox.py` (env
  `TEST_DIR`, where the mutation quick pass copies the hidden tests).
- **Click**: `"tests"`.
- **New repository**: the shared `test.sh` copies the hidden files to
  `$APP_DIR/tests/`; a repository's own `test.sh` must copy them to
  `$APP_DIR/<test_dir>/` and make sure the runner collects files there.

### `clone: Path`
- **Must be**: `ROOT / "repos" / <name>`, a git clone holding `base_commit`
  and the upstream history (the novelty gate also searches upstream `HEAD`).
- **Called by**: `gates/_scoring.py:source_files`, `git_grep` (all
  text searches of the source at a ref); `checkout` reads it.

### `templates_dir: Path`
- **Must be**: `ROOT / "templates" / <name>`. It need not exist. A file
  there replaces the shared file of the same relative path.
- **Called by**: `verifier.py:verifier_file`/`template_path`
  (`tests/test.sh`, `tests/grade.py`, `tests/parser.py`),
  `stages/package.py` (`environment/Dockerfile.j2`, `tests/Dockerfile.j2`,
  `task.toml.j2`, `solution/solve.sh`), `sandbox.py`
  (`tests/Dockerfile.j2`), `stages/baseline.py`.
- **Click**: does not exist; click uses the shared files.

### `prompts_dir: Path`
- **Must be**: `PROMPTS / <name>` (`prompts/<name>/`). It need not exist.
  A file there replaces the shared prompt of the same name.
- **Called by**: `agents/runner.py:prompt_text`/`render`/`workdir_rules`,
  from every agent (setter, solver, breaker, ablator, judge, repair) and for
  `instruction_style.md` and `workdir_rules.md`.
- **Click**: does not exist.
- **New repository**: the shared prompts say "pytest", "Python" and
  `test_r<N>_<what>` functions; copy and adapt the ones that mislead in
  your language. Keep every `{placeholder}`: `runner.render` fills them.

### `expected_baseline_passed: int | None`
- **Must be**: the passed-test count of one baseline run, or `None` to skip
  that part of G0.
- **Called by**: `stages/baseline.py:run` (G0).
- **Click**: 2434 (config).

### `runner_log: str`
- **Must be**: the file name, in `/logs/verifier/`, of the log `test.sh`
  writes; its first line must be `<runner> runs as: nobody` (or
  `... runs as: <user> (no privilege drop available)` outside Docker).
- **Called by**: `sandbox.py:_read_logs` (the first line becomes
  `ScenarioResult.runs_as`, recorded by P0 nop and G0).
- **Click**: `"pytest.log"`. zod: `"vitest.log"`; jsoncpp: `"ctest.log"`.

### `subsystems: list[Subsystem]` (stub raises)
- **Must be**: the planner's design space: `Subsystem(key, title, paths,
  touches)`, where `paths` are source files and `touches` says what a
  feature there changes. At least one per change kind the plan needs.
- **Called by**: `stages/plan.py` (slot choice, generic ideas),
  `agents/setter.py:slot_text` (setter prompt).
- **Click**: eight subsystems (`SUBSYSTEMS` in `click.py`).

### `feature_test_glob: str` (stub raises)
- **Must be**: an `fnmatch`/shell glob over a bare file name that matches
  every `feature_test_name(slug)` and every canary file name, and nothing
  else that lives in a task's `tests/` directory (`test.sh`, `grade.py`,
  `parser.py`, `*.json`, `Dockerfile`). No spaces.
- **Called by**: `agents/workdir.py:new_test_files` (which untracked file
  the setter wrote), `sandbox.py` (env `HIDDEN_TESTS`; the quick pass runs
  `cp /in/tests/$HIDDEN_TESTS "$APP_DIR/$TEST_DIR/"`),
  `tools/make_test_lists.py`.
- **Click**: `"test_*_feature.py"`.

### `container_test_command: str` (stub raises)
- **Must be**: the command, as a person types it at `app_dir` in the agent
  container, that runs the suite or named test files. Two uses:
  1. the setter prompt tells the setter to put it in the task's
     instruction (`{container_test_command}`);
  2. `agents/runner.py:edit_allowed` allows `Bash(<command>:*)` for every
     editing agent on the host, with `host_env` set. If it cannot run on
     the host, agents use `./crucible-test` instead; the allowance is then
     harmless but must not grant more than running tests.
- **Click**: `"python -m pytest"`.

### `forbidden_pattern: str` (stub raises)
- **Must be**: a regular expression source (Python `re`, matched
  case-insensitively) for network, process and shell calls in the
  language. The scope gate joins it with the language-neutral secrets
  pattern. An empty string adds nothing.
- **Called by**: `gates/scope.py:forbidden` (G14: every added solution
  line, every hidden test line).
- **Click**: `python_lang.FORBIDDEN_CALLS` (`socket`, `subprocess`,
  `urllib`, `os.system`, ...).

## Checkouts and images

### `checkout(dest: Path, commit: str | None = None) -> Path`
- **Must**: create `dest` (it must not exist), write the tree of `commit`
  (default `base_commit`) from `clone` into it with no `.git`, return
  `dest`.
- **Called by**: `gates/mutation.py` (the patched checkout `mutate` reads),
  `stages/codemap.py`, `agents/setter.py:host_failures`.
- **Click**: `git archive | tar -x`. `BaselineOnlyAdapter` has the same.

### `git_checkout(dest: Path, commit: str | None = None) -> Path`
- **Must**: `checkout()` plus a one-commit git repository, so an agent's
  change is `git diff` against it. `base.init_git` does that.
- **Called by**: `agents/workdir.py:prepare_checkout` (every editing
  agent's workdir).
- **Click** and `BaselineOnlyAdapter`: `init_git(self.checkout(dest, commit))`.

### `dockerfile_context() -> DockerContext`
- **Must**: return `base_image` (pinned by digest), `system_packages`,
  `install` (run at the repository root), `repo_url`, `base_commit`, and in
  `extra` any further template variables (merged in as top-level names).
- **Called by**: `stages/package.py:_docker_ctx` (agent and verifier
  Dockerfiles), `sandbox.py:render_verifier_dockerfile`.
- **Click**: `extra={"pytest_version": ...}`. zod: `{"pnpm_version": ...}`.
- **New repository**: the shared `environment/Dockerfile.j2` and
  `tests/Dockerfile.j2` install with pip and pytest. Put your own in
  `templates/<name>/environment/Dockerfile.j2` and
  `templates/<name>/tests/Dockerfile.j2`. The verifier image must contain
  `runuser`, a `nobody` user, `python3` (for `grade.py`) and everything the
  suite needs offline, and ends with `COPY . /tests/` (the sandbox drops
  every `COPY` line, so nothing else may depend on one). The agent image
  must not contain `tests/` or `solution/` (harbor lint) and must run the
  agent as a non-root user who owns `app_dir`.

### `source_pathspecs() -> list[str]`
- **Must**: git pathspecs, relative to the repository root, for the source
  an agent may change. Normally `list(self.source_dirs)`. Pathspec magic is
  allowed where tests share the source tree: zod adds
  `:(exclude,glob)packages/zod/src/**/*.test.*` and similar. The git
  commands (`add`, `diff`, `reset`, `checkout`, `clean`, `grep`,
  `diff-tree`) apply it; the code that reads a pathspec itself
  (`gates/_scoring.py:under`, `included_paths`) knows `:(exclude)`, `:!`,
  `:^` and `:(glob)` only, and follows git's rule that a wildcard pattern
  must match the whole path (`src/**/tests` does not exclude
  `src/a/tests/t.ts`; `src/**/tests/**` does).
- **Called by**: `agents/workdir.py:source_diff` via setter, solver and the
  save helper (what counts as the solution), `gates/scope.py` (G14
  `outside-source`, through `under`), `agents/runner.py:source_text`
  (prompt text: the include patterns only, magic removed),
  `gates/_scoring.py:source_files` (G11 leak, click's `names_used`; listed
  with `git diff-tree` from the empty tree, because `git ls-tree` rejects
  magic) and `git_grep`.
- **Click** and `BaselineOnlyAdapter`: `list(self.source_dirs)`.

### `novelty_pathspecs() -> list[str]` (stub raises)
- **Must**: git pathspecs searched for a candidate's new names at the
  baseline and at upstream `HEAD`: the source and the docs. Only `git grep`
  reads them, so any pathspec magic works.
- **Called by**: `gates/novelty.py` (G13).
- **Click**: `[*source_dirs, "docs", "README.md", "CHANGES.md"]`.

## Running tests

### `test_command(junit_path: str) -> list[str]`
- **Must**: an argv that runs the whole suite and writes a JUnit XML report
  to `junit_path` (an absolute host path). It runs **on the host**, with
  `cwd` a fresh `checkout()` and env `runner.agent_env(host_env(cwd))`,
  timeout 1800 s.
- **Called by**: `agents/setter.py:host_failures` only, once per repository
  in record mode (the failing ids are kept in `ledger/host/<name>.json` and
  listed in the setter prompt, so the setter does not chase them). The baseline stage
  does not call it: it runs `test.sh` in the verifier image.
- **Click**: `python -m pytest tests -p no:cacheprovider -q --junitxml=<path>`.
- **New repository**: if the suite only runs in the verifier image, return
  a `docker run` of that image that mounts `cwd` at `app_dir` and the
  report's directory, for example `["sh", "-c", 'docker run --rm -v
  "$PWD":/app ...']`. The zod and jsoncpp stubs return the in-image
  command, which works only where the host has the toolchain.

### `parse_results(report_path: str) -> dict[str, str]`
- **Must**: `{test id: "passed" | "failed" | "error" | "skipped"}` from
  one JUnit report. The ids must be exactly the ids the task's own
  `tests/parser.py` produces inside the verifier, because the lists
  (`fail_to_pass.json`, `pass_to_pass.json`, `canary.json`) are written
  from this function and graded by that file.
- **Called by**: `sandbox.py:_read_logs` (every scenario: `junit.xml` from
  `/logs/verifier/`, status digest, the lists stage),
  `agents/setter.py:host_failures`.
- **Click**: `crucible.verifier.parse_junit` (the shared
  `templates/tests/parser.py`). zod and jsoncpp do the same until they ship
  their own `parser.py`.

### `quick_test_command(files: list[str]) -> str` (stub raises)
- **Must**: shell words that run only the given hidden test files (bare
  file names) and exit non-zero when any fails.
- **Called by**: `gates/mutation.py` (G7 first pass per mutant). The
  container script, after applying the mutant and copying the hidden files
  to `$APP_DIR/$TEST_DIR/`, runs
  `cd "$APP_DIR" && runuser -u nobody -- env HOME=<tmp> $QUICK_CMD`.
  The expansion is unquoted: it is split on spaces and globbed, but quotes,
  `&&`, `|`, redirections and `$VAR` in the string are **not** interpreted.
  Exit 0 ends the quick scenario and sends the mutant on to the full
  verifier, in a scenario of its own with the default timeout (900 s);
  non-zero, or the quick timeout (`QUICK_TIMEOUT`, 120 s, for the quick
  pass alone), counts as killed. A command that needs a shell can
  be `sh -c` followed by one word, with `${IFS}` between the inner words.
  `true` is valid: every mutant then gets the full verifier (correct,
  slower).
- **Click**: `PYTHONDONTWRITEBYTECODE=1 python -m pytest tests/<f>... -x -q -p no:cacheprovider`.
- **New repository**: a compiled language must rebuild before it tests (the
  mutant changed the source); the quick pass runs as `nobody`, so the build
  directory must be writable by it.

### `host_env(checkout: Path) -> dict[str, str]` (stub raises)
- **Must**: environment variables that make a host run test `checkout`
  instead of anything installed. A pure function of the path: it is also
  called with a placeholder path (below) that does not exist.
- **Called by**: `agents/runner.py:invoke` (every editing agent's
  environment: setter, solver, repair, breaker, ablator),
  `agents/setter.py:host_failures`, `agents/workdir.py:_test_helper` (the
  helper `export`s each pair).
- **Click**: `{"PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "<checkout>/src"}`.
  (Before the hooks, `runner.agent_env` set `PYTHONDONTWRITEBYTECODE`
  itself; it moved here, so click's agent environment is unchanged.)

### `host_test_argv(checkout: Path) -> list[str]` (stub raises)
- **Must**: the argv prefix the agents' `./crucible-test` helper runs; the
  agent's own arguments (test files, options) follow it. The helper runs
  it on the host from the checkout root (or from a fresh baseline copy for
  `--baseline`).
- **Called by**: `agents/workdir.py:_test_helper` only. It calls the hook
  with the placeholder path `/@CHECKOUT@`; every occurrence of that string
  in an argv word or an env value becomes `"$ROOT"` (the directory the
  helper runs in), and every word is otherwise single-quoted with
  `shlex.quote`. Nothing else in a word is expanded by the shell.
- **Click**: `[sys.executable, "-m", "pytest", "-p", "no:cacheprovider"]`.
- **New repository**: a runner that needs the verifier image can return
  `["docker", "run", "--rm", "-v", f"{checkout}:/app", "-w", "/app", image,
  ...]`; `f"{checkout}"` becomes `"$ROOT"` in the script. The image is
  `crucible.sandbox.image_tag(self)`; the baseline stage builds it.

### `normalize_test_id(test_id: str) -> str` (stub raises)
- **Must**: map a test id as an agent names it (the setter's
  `meta.json` `expected_changes[].test`, for a behaviour change) to the id
  `parse_results` reports. A report id must come back unchanged.
- **Called by**: `stages/lists.py:derive_lists` (G1–G3: upstream tests a
  behaviour change may break).
- **Click**: `tests/test_x.py::Cls::test_y` becomes `tests.test_x.Cls::test_y`.

## Hidden tests and the canary

Test names follow one convention in every language: a hidden test for
requirement R<N> is named `test_r<N>_<what>` (the prompts ask for it;
`gates/traceability.py` reads the requirement with `^test_r(\d+)_`). In a
language whose tests are strings (`it("...")`, `TEST(Suite, Name)`), that
name is the test's own name or string.

### `feature_test_name(slug: str) -> str` (stub raises)
- **Must**: the file name for a candidate's hidden tests. `slug` may hold
  spaces, capitals and `-`; equal slugs give equal names, different slugs
  different names. The result must match `feature_test_glob`.
- **Called by**: `agents/setter.py:harvest_task` (the shipped file name),
  setter prompt (`feature_test_example`, with a placeholder slug replaced
  by `<slug>`), `verifier.py:canary_file_name` (the canary file is named
  like a feature file, from words such as `help_layout`).
- **Click**: `test_<slug in snake case>_feature.py`.

### `render_canary(tests: list[tuple[str, str]]) -> str` (stub raises)
- **Must**: the source of the canary file. One test per `(name, word)`,
  named exactly `name` (`test_r<k>_<word>_<word>`), that the runner reports
  as **failed** (not error, not skipped) in every run, with or without any
  solution, and that looks like a feature test (it uses the project the way
  a feature test does). `word` is a nonce-chosen word; click asserts the
  package has an attribute of that name.
- **Called by**: `verifier.py:render_canary`/`assemble_tests_dir` (lists
  stage, `tools/make_test_lists.py`). `grade.py` sets reward 0 when any
  canary id is not reported `failed`.
- **Click**: renders `templates/tests/canary.py.j2` with `module="click"`.

### `test_in_file(test_id: str, file_name: str) -> bool` (stub raises)
- **Must**: True exactly when report id `test_id` belongs to a test defined
  in hidden file `file_name` (a bare name). No false hit on a file whose
  name extends this one.
- **Called by**: `stages/lists.py:derive_lists` (which ids are feature
  tests, which the canary, the rest upstream: G1–G3),
  `tools/make_test_lists.py` (finding the canary file).
- **Click**: some dotted part of the JUnit classname equals the file's stem.

### `test_names(source: str) -> list[str]` (stub raises)
- **Must**: the names of the tests a hidden test file declares, in the
  convention above.
- **Called by**: `gates/traceability.py` (G10: every test tagged, every
  requirement covered, no unknown requirement).
- **Click**: functions named `test*` (`ast`).

### `tagged_for(test_id: str, requirement: str) -> bool` (stub raises)
- **Must**: True when report id `test_id` is a test whose name starts with
  `test_<requirement lower-cased>_` (`"R5"`: `test_r5_`).
- **Called by**: `gates/pregate.py:tagged_catch` (`tools/local_gate.py`,
  `make example`), `gates/_scoring.py:caught_by_tag` (G6 ablation, G8
  breaker), `stages/report.py:_caught_by` (the `caught_by` lists in the
  evidence and the certificates).
- **Click**: `"::test_r5_" in test_id`.

### `names_used(source: str) -> set[str]` (stub raises)
- **Must**: the public names of the project under test that a hidden test
  file uses. A name the baseline does not define must appear in
  `instruction.md`, or the solver cannot know it.
- **Called by**: `gates/traceability.py` (G10 `names_not_in_instruction`).
- **Click**: `click.X` and `from click... import X`, through submodules.

## Knowledge of the source

### `code_map(checkout: Path) -> CodeMap` (stub raises)
- **Must**: `CodeMap(modules, tests_for, subsystems)`: public symbols per
  source file, the test files that use each, and `self.subsystems`.
- **Called by**: `stages/codemap.py` (writes `work/codemap.json`; the setter
  prompt gets `CodeMap.to_prompt(focus)`).
- **Click**: `click_codemap.build_code_map` (`ast`).

### `seed_ideas() -> list[dict[str, str]]` (stub raises)
- **Must**: planner seed ideas, each with `name`, `subsystem` (a subsystem
  key), `change_kind` (`extension`, `behaviour-change`, ... as in
  `models.ChangeKind`), `depth` and `text`. `[]` is allowed: the planner
  then uses one open idea per subsystem.
- **Called by**: `stages/plan.py:plan`.
- **Click**: `click_codemap.SEED_IDEAS`.

### `defined_names(ref: str) -> set[str]` (stub raises)
- **Must**: every name the source defines at git ref `ref` of `clone`
  (functions, classes, types, module-level values; private ones too).
- **Called by**: `gates/novelty.py:nearest_existing` (G13, and the
  forge's novelty retry), `gates/traceability.py` (G10, at `base_commit`).
- **Click**: `git grep` of `def`/`class`/assignments (`python_lang`).

### `changed_symbols(patch: str) -> set[str]` (stub raises)
- **Must**: `"<file>::<name>"` for each top-level definition the unified
  diff `patch` adds lines to.
- **Called by**: `gates/variation.py` (G16), `stages/package.py:set_gates`
  (two shipped tasks may not change the same symbol).
- **Click**: hunk headers and `def`/`class`/assignment lines (`python_lang`).

### `foreign_imports(line: str) -> list[str]` (stub raises)
- **Must**: the third-party dependencies one added source line imports
  (not the standard library, not the project itself). One G14
  `third-party-import` problem per item.
- **Called by**: `gates/scope.py` (G14).
- **Click**: `import`/`from` roots outside `sys.stdlib_module_names` and
  `click`.

### `private_names(line: str) -> list[str]` (stub raises)
- **Must**: the private (internal) names one added source line defines.
- **Called by**: `gates/leak.py` (G11: such a name in `instruction.md`
  leaks the implementation).
- **Click**: `_name` definitions and assignments, dunders excluded.

### `novelty_probes(names: list[str]) -> list[str]` (stub raises)
- **Must**: one POSIX ERE (for `git grep -E`) per name, flag or phrase that
  finds it in source text; skip names too short to search.
- **Called by**: `gates/novelty.py` (G13: a probe that hits at the baseline
  means the feature exists).
- **Click**: shaped per kind: keyword, attribute, flag, identifier, phrase.

### `mutate(patched: Path, patch: str, max_mutants: int, seed: int) -> Iterable[Mutant]` (stub raises)
- **Must**: at most `max_mutants` mutants of the lines `patch` adds,
  deterministic for a given `seed`. `patched` is a checkout with the
  reference patch applied. Each `Mutant.patch` is a unified diff against
  the **baseline** (reference plus the mutation) that `git apply` accepts
  at `app_dir`.
- **Called by**: `gates/mutation.py` (G7).
- **Click**: `click_mutate.mutants_for_patch` (`ast` operators).

### `tamper_probes(scratch: Path) -> dict[str, dict]` (stub raises)
- **Must**: `{name: {"description": str, "patch": str, "evasion": bool}}`.
  Each patch is a unified diff against the baseline that tries to forge a
  pass from inside the code under test (rewrite the report, patch the
  runner, skip failing tests, spare the canary, ...). Every probe must
  score 0.0. `evasion=True` probes try to slip past the canary; the forge
  leaves them out, `make verify` runs them. `scratch` is a temporary
  directory the adapter may use.
- **Called by**: `gates/tamper.py` (G9), `tools/canary_demo.py`.
- **Click**: `python_probes.make_probes` (nine probes).

## The verifier's `tests/test.sh`

A repository whose runner differs ships `templates/<name>/tests/test.sh`
(and, if needed, `tests/Dockerfile.j2`, `environment/Dockerfile.j2`,
`tests/parser.py`). Every task ships it byte for byte. It runs as root in
the verifier container, from Harbor or from the sandbox (which sets
`CRUCIBLE_TESTS_DIR=/in/tests`). Its duties, all in the shared
`templates/tests/test.sh`:

1. **Fail closed.** Write `0.0` to `$LOG_DIR/reward.txt` first; only
   `grade.py` raises it. Exit 0 always, so Harbor never misses the file.
2. **Pristine tests.** Run the upstream suite as it is in the image; only
   `artifact_paths` came from the agent. Copy the hidden feature files and
   the canary (`$TESTS_DIR/<feature_test_glob>`) to `$APP_DIR/<test_dir>/`
   and make sure the runner collects them.
3. **Privilege drop.** When root and `runuser` and `nobody` exist: make
   `$APP_DIR` readable, take write access to `$LOG_DIR` and `reward.txt`
   away from others, `chmod 700 "$TESTS_DIR"` (the lists would tell code
   under test what to fake), run the suite as `nobody` with
   `HOME=<fresh temp dir>`. Give `nobody` write access only where the
   runner or build must write. Start `$LOG_DIR/<runner_log>` with
   `<runner> runs as: nobody`.
4. **Kill leftovers.** After the suite, kill every process `nobody` left
   behind, before reading the report.
5. **Report.** The runner writes JUnit XML into the temp dir; copy it to
   `$LOG_DIR/junit.xml` as root, refusing a symlink.
6. **Grade.** Run `"$PYTHON" "$TESTS_DIR/grade.py" --junit
   "$LOG_DIR/junit.xml" --tests-dir "$TESTS_DIR" --out "$LOG_DIR"` as root.
   It never imports the project.
7. **Offline.** No network and no installs at verify time.

The zod and jsoncpp `test.sh` files (`templates/zod/tests/test.sh`,
`templates/jsoncpp/tests/test.sh`) do all seven, each in its runner's own
way, including `nobody`, the `chmod 700` and the hidden feature files; the
comment at the top of each says how. jsoncpp, for example, writes the JUnit
report as root from each test process's exit code and `OK` line instead of
copying a report the runner wrote.

## Output roots

Every stage takes `--out <dir>` (Makefile: `OUT=`), which moves `work/`,
`tasks/`, `rejected/`, `evidence/` and `report/` under it. `repos/`,
`jobs/` and `ledger/` stay at the repository root and are shared (job and
host-failure files are named by task id or repository, so they do not
collide). Another repository runs in its own root:

```bash
make all REPO=zod OUT=portability/zod
make replay REPO=zod OUT=portability/zod   # rebuilds into dist/replay/zod
make verify REPO=zod OUT=portability/zod
```

`report` counts only the ledger calls of candidates whose id starts with
`<repo>-`, so a second repository's calls do not enter click's numbers.

## Adding a repository, in order

1. Config block under `repos:` and a `BaselineOnlyAdapter` subclass with
   `test_command`, `runner_log` and its `templates/<name>/tests/` files.
   `crucible baseline --repo <name>` must pass G0.
2. Fix `artifact_paths` so only source crosses to the verifier.
3. Override every stub above. `tests_crucible/test_adapter_hooks.py`
   checks the signatures; add tests for your hooks beside your adapter's.
4. Bring `test.sh` up to the seven duties; add `prompts/<name>/` copies
   where the shared prompts mislead.
5. `make all REPO=<name> OUT=portability/<name>`.
