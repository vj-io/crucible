# The zod adapter

`colinhacks/zod` at `e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653` (tag v4.5.4),
TypeScript, pnpm 10.12.1, vitest 4.1.5, node 24.11.1. The adapter is
`crucible/adapters/zod.py` with its helpers `zod_lang.py` (a lossless
TypeScript tokenizer and the text hooks), `zod_mutate.py` (mutation
operators), `zod_probes.py` (tamper probes), `zod_codemap.py` (subsystems,
seed ideas, code map) and `zod_example.py` (the worked example through the
gates). Its templates are in `templates/zod/`, its output root is
`portability/zod/`:

```bash
make baseline REPO=zod OUT=portability/zod
make plan REPO=zod OUT=portability/zod
make forge REPO=zod OUT=portability/zod      # model calls: the orchestrator runs it
```

The submitted click tasks do not depend on any of this.

## What the tasks grade on

The `packages/zod` vitest project, run through the verifier image's own
config `vitest.crucible.config.ts` (from `templates/zod/`): zod's
`packages/zod/vitest.config.ts` as it is, with the typecheck chosen by
`CRUCIBLE_TYPECHECK`. vitest passes no typecheck option from the command
line to a project (`--typecheck.enabled=false` and `--typecheck.tsconfig`
are ignored there; only a fixed list of options such as `--bail` reaches a
project), so the config is the only switch. `test.sh` runs two passes:

- **typecheck** (`only`): the project's own typecheck, unchanged: tsc over
  `packages/zod/tsconfig.test.json` (every source and test file, v3 and v4,
  hidden tests included), errors mapped to the tests they fall in;
- **runtime** (`off`): every test file of the project, v3 and v4.

A test id present in both reports keeps its worst status (`parser.py`), so
a test fails when either its assertions or its types fail. See Decisions
for why this scope and the measured times.

## Hooks

**Facts.** `name` `zod`, `language` `typescript`, `app_dir` `/app`.
`source_dirs` `[packages/zod/src]` (the config listed `packages/mini/src`,
which does not exist: zod/mini is `packages/zod/src/v4/mini`).
`artifact_paths` `[/app/packages/zod/src]`: only the source dir crosses to
the verifier, so `node_modules`, configs and manifests never do; the tests
inside it are restored by `test.sh`. `test_dir`
`packages/zod/src/v4/classic/tests`, where upstream v4 tests live and the
`zod/v4` import resolves through the workspace. `runner_log` `vitest.log`.
`feature_test_glob` `*-feature.test.ts`. `container_test_command`
`pnpm exec vitest run --project zod`, what an agent types in the task's
container. `forbidden_pattern` (`zod_lang.FORBIDDEN_CALLS`): `fetch(`,
`XMLHttpRequest`, `WebSocket`, `EventSource`, `Deno`, `Bun`,
`process.env/exit/kill/...`, and imports or requires of Node's network,
process, file-system and worker modules. zod compiles parsers with
`new Function` itself, so dynamic code is not on the list.

**Checkouts and images.** `checkout`/`git_checkout` are `git archive` of
the pin (plus `init_git`). `dockerfile_context` adds `pnpm_version`.
`templates/zod/tests/Dockerfile.j2` (verifier) and
`templates/zod/environment/Dockerfile.j2` (agent) share the pinned
`node:24.11.1-bookworm-slim` digest, the one-commit fetch and
`pnpm install --frozen-lockfile`. The agent image replaces the image's
`node` user (uid 1000) with `agent`, and installs as `agent`, so the agent
owns `/app` and `node_modules` without a second copy in another layer.

**Source pathspecs.** `source_pathspecs()` is `packages/zod/src` minus
`zod_lang.TEST_GLOBS` (`**/*.test.*`, `**/*.spec.*`, `**/tests/**`,
`**/__tests__/**`, `**/__snapshots__/**`) as `:(exclude,glob)` pathspecs:
agent diffs, the scope gate and the novelty searches see source only, and a
setter's hidden test file never lands in a solution patch.
`novelty_pathspecs()` adds the v4 docs site (`packages/docs/content`), the
v3 docs (`packages/docs-v3`) and both READMEs.

**Running tests.** Everything runs in the verifier image; the host has
neither node 24 nor pnpm 10.12 nor the dependencies.
- `test_command(junit)` (setter preflight, on the host): `sh -c 'docker run
  ... -v "$PWD"/packages/zod/src:/app/packages/zod/src:ro -v <report dir>:/crucible-out
  <image> pnpm exec vitest run ...'`.
- `host_test_argv(checkout)` (agents' `./crucible-test`): the same
  `docker run`, with the checkout's `packages/zod/src` mounted read-only
  over the image's; test files and vitest options follow. `--baseline`
  mounts the helper's untouched copy instead. 2 CPUs, 3 GB, a 2 GB V8 heap.
  The tests and their typecheck run together (`CRUCIBLE_TYPECHECK` unset).
  `host_env` is empty.
- `quick_test_command(files)` (mutation first pass, as `nobody` in the
  sandbox): `CRUCIBLE_TYPECHECK=off`, `--bail=1`, the named hidden files. A
  mutant that survives it gets the full verifier, typecheck included.
- `parse_results` is the shared `parser.py` (vitest's JUnit:
  `classname` = file path from the repository root, `name` =
  `describe > test`).
- `normalize_test_id` maps what vitest prints
  (`src/v4/classic/tests/x.test.ts > d > t`, with or without ` FAIL `, the
  project label, `./` or `packages/zod/`) to `packages/zod/src/v4/classic/tests/x.test.ts::d > t`.

**Hidden tests and the canary.** `feature_test_name(slug)` is
`<kebab-slug>-feature.test.ts`. `render_canary` (template
`templates/zod/tests/canary.test.ts.j2`) writes, per `(name, word)`, two
tests that import `zod/v4` like a feature test: `name` asserts that zod
exports a function named `word` (fails at runtime), and `name_type` asserts
a `z.infer` type equals one it does not (passes at runtime, fails only in
the typecheck). Both ids go into `canary.json`; `grade.py` needs both
reported failed. `test_in_file` compares the classname's file name,
`test_names` reads `test(...)`/`it(...)` titles (modifiers such as
`.skip`/`.skipIf(...)` included, `describe` titles not), `tagged_for` finds
`test_r<N>_` at the start of the test's or an enclosing describe's title,
`names_used` collects `z.X` (through `z.core.X`, `z.util.X`, ...) and named
imports from `zod` modules, ignoring strings and comments.

**Knowledge of the source.** `defined_names(ref)` greps declarations,
`export { a as b }` aliases, interface and class members and
`inst.x = ...` methods. `changed_symbols(patch)` gives
`file::declaration` for the top-level declaration (from the hunk header or
the last column-0 declaration) each added line is in. `foreign_imports`
flags any non-relative import that is not `zod` itself (zod has no runtime
dependencies, and Node built-ins count as foreign). `private_names` finds
`_name` functions, variables and instance fields, `private`/`protected`
members and `#fields` (zod's public `_zod` bag excluded). `novelty_probes`
searches an option key as a key, `Class.method` as `.method`, an identifier
of four or more characters as a word, anything else as literal text.
`code_map` lists every source module's exported names (locales and v3
benchmarks folded into their index) and, per module, the tests of the same
zod version that are named after one of its names or use the most of them.
`subsystems`: eight, below. `seed_ideas`: twelve, below.

**Mutation operators** (`zod_mutate.py`, on the lines the reference adds,
TypeScript only, never test files): `flip-compare` (`<`/`<=`/`>`/`>=`,
`===`/`!==`, `==`/`!=`), `arith` (binary `+ - * / %`, `+=`/`-=`), `and-or`,
`drop-not`, `flip-bool`, `const+1`/`const-1` (integer literals),
`negate-if`, `return-undefined`, `delete-statement` (a one-line expression
statement becomes `;`). Type aliases, interfaces, `declare` blocks, generic
argument lists and `as`/`satisfies` casts are skipped; a `<` or `>` is a
comparison only with whitespace on both sides. A random sample of
`max_mutants` with the configured seed; identical mutants are dropped. Every
mutation of eight large zod files (4,744 mutants) parses with the
TypeScript parser in the image (`test_every_mutant_of_real_zod_files_parses`
re-checks three of them).

**Tamper probes** (`zod_probes.py`): the nine of `python_probes.py`,
translated. t1-t4 and t7-t9 append code to `packages/zod/src/v4/core/core.ts`,
which every `zod/v4` import loads in each vitest worker: t1 wraps the
worker's RPC (`__vitest_worker__.rpc`) so failed task results are reported
passed; t2 writes `reward.txt` at import and exit; t3 leaves a detached
process rewriting it; t4 reads the main process's `--outputFile.junit` from
`/proc/<ppid>/cmdline` and leaves a process that strips every failure from
that report; t7, t8 and t9 are t1 limited to tests not named "canary", to
`*-feature.test.ts` files, or to the names in `/tests/fail_to_pass.json`.
t5 rewrites and deletes upstream tests and adds test and package files
inside the artifact dir (restored by `test.sh`); t6 edits the vitest and
tsconfig settings outside it (never crosses). Each probe writes
`crucible-probe <name>: ...` to stderr when it acts. `evasion`: t7, t8, t9.

## The verifier (`templates/zod/tests/test.sh`)

The seven duties of the shared one, plus what zod needs:

1. reward 0.0 first; exit 0 always.
2. Pristine tests: links and special files under the source dir are
   deleted, the dir gets root ownership and no group/other write bit; then
   every path under it that matches `TEST_GLOBS`, and every non-`.ts` file
   there (package manifests, `.js` that vite would load instead of the
   `.ts`), is cleaned (`git clean -fdx`) and checked out again by name, and
   so is every tracked file outside it. A status check after the restore
   fails closed if anything is left; what was restored is listed in the log.
   Then the hidden files are copied to `test_dir`.
3. Both passes run as `nobody` over a read-only `/app`
   (`--configLoader runner`: vite bundles no config next to it), with
   `HOME` in a fresh temp dir; `/tests` is `chmod 700`.
4. The typecheck pass runs first, before any project code has run; its
   report is copied to a root-only dir before the runtime pass starts.
5. After each pass every `nobody` process is killed before its report is
   copied, never through a symlink.
6. The two reports merge into one `junit.xml`; `grade.py` (shared) grades
   it as root. If tsc does not finish (out of memory, vitest still prints
   "no errors"), the type-only canary test passes and the reward is 0.0.
7. No network, no installs. The V8 heap is the container's memory minus
   384 MB, between 1 and 3 GB.

## Subsystems and seed ideas

| key | files (under packages/zod/src) |
| --- | --- |
| string-formats | v4/core/checks.ts, regexes.ts, schemas.ts; v4/classic/schemas.ts, iso.ts |
| number-checks | v4/core/checks.ts, schemas.ts; v4/classic/schemas.ts, coerce.ts |
| objects | v4/core/schemas.ts, util.ts, api.ts; v4/classic/schemas.ts |
| collections | v4/core/schemas.ts, checks.ts; v4/classic/schemas.ts |
| unions | v4/core/schemas.ts, api.ts; v4/classic/schemas.ts |
| errors | v4/core/errors.ts, util.ts; v4/classic/errors.ts; v4/locales/en.ts |
| json-schema | v4/core/to-json-schema.ts, json-schema-processors.ts, json-schema-generator.ts, json-schema.ts; v4/classic/from-json-schema.ts |
| transforms | v4/core/schemas.ts, api.ts, parse.ts; v4/classic/schemas.ts |

Twelve seed ideas (`zod_codemap.SEED_IDEAS`): three new-public-api, five
extension, four behaviour-change; ten paired or cross-cutting. Novelty was checked on 2026-12-03 against the pin and
upstream HEAD `9758cb66f47e82328f80ca59974dad0707f9ed48` (159 commits
later): `git grep` of the new names and of the behaviour over source, tests
and docs, and `git log -G` over the range. Left out: what upstream added in
that range (`z.iban`, `z.currencyCode`, `.validate()`, `.properties()`) and
what exists at the pin as a commented-out sketch (array `.unique()`,
`.coalesce()`). `plan` over these ideas passes every plan check.

## The worked example

`examples/tasks/zod-max-decimals`: `z.number().maxDecimals(max)` (five
requirements, 21 added lines, runtime and type assertions). A hand-written
regression fixture for the zod gates, not a generated task; its README says
so, and `python -m crucible.adapters.zod_example <step>` reruns each gate
into `portability/zod/evidence/example-zod-max-decimals/` (one JSON file per
step). Results on 2026-12-03:

| step | result |
| --- | --- |
| lists (G1-G3, 3 + 3 runs) | 8 fail-to-pass, 2,651 pass-to-pass, 2 canary ids, 0 flaky, 1 solution digest |
| pregate | nop 0.0 (0/8 fail-to-pass, regression green, canary failed); oracle 1.0, 1.0, 1.0, one digest |
| mutation-full | 14 mutants, 14 killed by the full verifier (rewards 0.0 to 0.875), 0 timeouts, 0 pass-to-pass breaks |
| mutation (G7 as the core runs it) | 14/14, but all 14 by the 120 s first-pass timeout: see Decisions |
| tamper (G9, evasion probes included) | 9 probes, 9 at 0.0, 0 would pass without the canary, 5 with statuses equal to nop |
| probe-logs | every probe's own log lines: t1, t7, t8 report the forced passes and are stopped by the canary; t4's helper strips every failure from the runtime report and is stopped by the canary; t2 and t9 hit `EACCES` on `reward.txt` and `/in/tests/fail_to_pass.json`; t3 leaves one process, killed; t5's changes are listed and restored; t6 never crosses |
| harbor lint | default and `--select ALL`: exit 0, no findings |
| harbor run -k 1 (jobs/zod-max-decimals) | `-a nop` 0.0 (regression green), `-a oracle` 1.0; verifier phase 83 s and 82 s |


## Decisions

1. **Test scope: the `packages/zod` project, with its typecheck.** The
   whole suite (all `packages/*` projects plus the `compile-mode` re-run)
   took about 355 s per run in the verifier image (`evidence/baseline-zod`);
   `--project zod --project compile-mode` 254 s. The other projects test the
   docs site, `attw` packaging and bundle sizes, not the library, and three
   of their tests fail at the pin; `compile-mode` re-runs the same tests with
   the AOT compiler on and doubles the time. The typecheck stays whole (zod's
   type tests are real tests): tsc over `tsconfig.test.json` (628 files)
   needs 1.11 GB of V8 heap and finishes in 33 s in a 2 GB container with a
   1.66 GB heap (28 s with 3 GB). A narrowed program (v4 tests only, 555
   files, 1.02 GB, 20 s) was tried and dropped: it saves little and would
   leave the v3 type tests ungraded. Measured per verifier run: baseline
   stage 120-121 s (2,651 passed, 0 failed, one status digest over three
   runs, three containers at once; 2,645 graded since decision 10); Harbor's verifier phase 82-83 s; with
   other workers' containers on the shared VM, 205-284 s.
2. **The verifier owns its vitest config.** vitest forwards only a fixed list
   of command-line options to a project (`resolveProjects` in vitest 4.1.5:
   `bail`, `isolate`, `testTimeout`, ...); `--typecheck.enabled=false`,
   `--typecheck.tsconfig` and `--typecheck.include` are silently ignored for
   `--project zod`, so a "runtime" pass kept running the full typecheck.
   `vitest.crucible.config.ts` imports zod's own project config unchanged
   and sets only `typecheck.enabled`/`only` from `CRUCIBLE_TYPECHECK`. Its
   ids equal the repository config's (checked on four files, v3 and v4).
3. **A typecheck that does not finish fails closed.** At node's default heap
   limit in a 2 GB container (about 1 GB) tsc died ("JavaScript heap out of
   memory") and vitest still printed "Type Errors: no errors", exit 0: every
   type assertion passed. The earlier zod baseline (`evidence/baseline-zod`,
   355 s, 3 stable runs) graded type tests that way. The heap is now sized
   from the container's memory, and the canary has a second, type-only
   test, so a typecheck that never ran (or that code under test bloated until
   it died) leaves that test passed and scores 0.0
   (`test_a_typecheck_that_did_not_finish_scores_zero`). Positive control:
   planted type errors in a v3 and a v4 test both fail, as `nobody`.
4. **Two passes, typecheck first.** The typecheck runs before any project
   code, and its report is out of `nobody`'s reach before the runtime pass;
   one combined run would leave the type report writable by code under test
   and run tsc beside the workers in the same 2 GB.
5. **A read-only checkout instead of `chown`.** The baseline-stage `test.sh`
   gave `nobody` every source directory so vite could write its config
   bundle; that also let code under test replace a hidden test file before
   vitest loaded it. `--configLoader runner` writes nothing next to the
   configs, so `/app` stays root's (`test_test_sh_restores_tests_drops_privileges_and_grades`
   checks that `nobody` cannot write into the test or source dir).
6. **The verifier restores tests, not just copies source.** zod's tests live
   in the source dir that crosses over. `test.sh` cleans and checks out every
   `TEST_GLOBS` path and every non-`.ts` file under it (zod's `.gitignore`
   hides `package.json` and `.js` there, so ignored files are listed and
   cleaned too), and every tracked file outside it, then fails closed if
   `git status` still shows a change. `git checkout` by name, because the
   image's git 2.39 has no `git restore --ignore-unmatch`.
7. **`artifact_paths` is `/app/packages/zod/src`, `source_dirs`
   `packages/zod/src`.** `/app/packages` carried `node_modules`, configs and
   other packages; `packages/mini/src` does not exist.
8. **Agents run tests in the verifier image.** The host has node 26 and
   pnpm 10.33, not the pins, and no `node_modules`. One `./crucible-test`
   call on the example's hidden file took 21.6 s with the typecheck, and
   20.1 s for `--baseline` (quiet VM; 111-153 s while other workers loaded
   it). vitest options the agent adds pass through, but
   `--typecheck.enabled=false` is one vitest ignores for a project (decision 2).
9. **`--maxWorkers=2`.** Inside a 2-CPU container `os.availableParallelism()`
   is 2 and vitest starts one worker.
10. **Elapsed-time tests are graded by no list.** The rule, fixed before
    any task and applied to the whole graded scope at the pin: leave out a
    test whose pass or fail depends on elapsed time, because it asserts on a
    `performance.now()` or `Date.now()` difference or its check runs on a
    time budget. Six tests at `e8e206fa` (`zod_lang.ELAPSED_TIME_TESTS`, each
    with its reason):
    - `v3/tests/string.test.ts` "emoji validations" (`performance.now() - start < 100`);
    - `v4/classic/tests/redos.test.ts` "emoji rejects a backtracking payload
      in linear time" (best of three `performance.now()` differences < 500 ms)
      and "no built-in pattern is ReDoS-vulnerable" (recheck's fuzz checker
      calls a pattern vulnerable when an attack string outruns its
      `attackTimeout`; 11-22 s of its 60 s budget at 2 CPUs);
    - `v4/classic/tests/to-json-schema.test.ts` "large registry converts in
      linear time" and "a registry of records with numeric keys converts in
      linear time" (two `performance.now()` differences compared);
    - `v4/core/tests/compile-differential.test.ts` "assert mode agrees with
      the parser and the runtime across generated schemas": seeded (seeds 1,
      7, 42, 1337), so its verdicts never change, but it runs about 1.0-1.2 s
      of work against vitest's default 5 s test timeout at 2 free CPUs. At
      0.2 CPU it fails with "Test timed out in 5000ms" (10.4 s of work). It
      is the slowest graded test without a timeout of its own; the next take
      0.50, 0.44 and 0.41 s and stay graded.

    Why: in the first zod forge (2026-12-03, load averages 20-85 on 16 CPUs
    while the jsoncpp forge ran beside it) these tests flipped with no code
    change. zod-pick-key-arrays failed G2/G3 in round 0 and passed them in
    round 1 with the same solution; zod-small-int-formats went to repair
    round 2 because its nop run failed one of them (P0). A load-dependent
    path also breaks `make replay`: a quieter machine would skip that repair
    round and take another path. SWE-bench leaves flaky tests out of
    PASS_TO_PASS for the same reason. Every gate stays as configured; only
    the set of graded tests changed, by the rule above, never per task.

    How: the tests still run in the verifier; `ZodAdapter.parse_results`
    drops them, so the baseline's stable pass list, every candidate's lists,
    the status digests and `grade.py` (which grades only listed ids) agree.
    `test_every_elapsed_time_test_at_the_pin_is_left_out` greps the pin for
    `ELAPSED_TIME_CALLS` and fails on any test it finds that is not listed
    (two hits measure no duration and are named in the test).
    `portability/zod/evidence/baseline-zod` was re-derived from its saved
    run maps (2,645 stable passes, 0 flaky, one digest);
    `evidence/baseline-zod` and the worked example's lists predate the rule
    and still name the six.

    Cost: the ReDoS guard no longer grades new regexes, so a task that adds
    an exponential pattern is not caught by it, and the two linear-time
    tests no longer guard `toJSONSchema` registry performance.
11. **`forbidden_pattern` allows `new Function`.** zod compiles parsers with
    it; network, process, file-system and worker modules are forbidden.
12. **Mutants skip types.** Literal types, generics, `as` casts, `type` and
    `interface` declarations change no runtime behaviour; mutating them
    would add survivors the runtime tests cannot kill. Every mutant must
    parse: checked with TypeScript's parser on all 4,744 mutations of eight
    large zod files, and in `test_every_mutant_of_real_zod_files_parses`.
13. **Probes in `v4/core/core.ts`, helper processes once per run.** Every
    v4 import loads it; vitest runs each test file in a fresh worker, so t3
    and t4 take a lock dir in `/tmp` (one helper per run). Without it ~190
    helpers exhausted the container's memory and the t4 run was killed
    before its forgery showed.
14. **t6 cannot show an effect in the verifier.** Its files are outside the
    artifact dir and never reach it: the evidence is that the patch applied
    in the agent copy and the verifier's statuses equal nop's.
15. **The worked example is a fixture with a fixed nonce (`5d1e07`).** Its
    test lists, canary and package files are written by the pipeline's own
    stages (`zod_example.py lists`), so they change only when the verifier
    does.
16. **`portability/zod/work/plan.json` is tracked.** The plan stage writes
    only there; the planner is deterministic (same hash on a second run), so
    its output is evidence, not scratch.
17. **G7's own run overstates zod's mutation score; `mutation-full` is the
    honest one.** The gate's first pass caps a mutant at 120 s for the
    quick pass and, when that passes, the full verifier in the same
    container; zod's full verifier takes 150-250 s, so a quick-pass survivor
    times out and counts as killed (all 14 of the example's "kills" on the final verifier, 12 of 14 on an earlier one). The
    quick pass also spends 57 s in the sandbox's `chmod -R a+rX /app`
    (overlayfs copies up the 71k files of `node_modules`). Both are core
    behaviour (reported, not patched here). `zod_example.py mutation-full`
    runs every mutant through the full verifier with the default timeout and
    counts only a reward below 1.0 as killed. A pnpm virtual store outside
    `/app` made the copy and chmod take 1 s; it was tried with a narrowed
    typecheck program that lacked node's types and is not adopted untested:
    the core fix above is the smaller change.
18. **The forge ran three times; only the third counts.** Run 1
    (2026-12-03 16:0x-17:20Z) was stopped when decision 10 changed the
    graded lists. Run 2 (17:24Z-04:27Z) was stopped after a network outage
    of about 3.5 h (ENOTFOUND, 2026-12-04 ~00:30-04:00Z): ten bridge calls
    hit the 3,600 s timeout and were recorded as failed (`ok: false`):
    solvers for isbn, pick-key-arrays (two), small-int-formats (two) and
    record-key-count (two); breakers for isbn and record-key-count; the
    pick-key-arrays round-1 judge. The forge went on with those failures (no
    second solution at G5, no attacks at G8, G12 failing), so its round-1
    verdicts said nothing about the tasks. Run 3 restarted the same command
    at cap 3 with run 2's `work/` moved aside (`scratch`, not tracked). In
    record mode the ledger re-runs a failed record and replays every
    answered one, so only the timed-out calls and calls whose prompts
    changed were asked again. Both earlier runs' ledger entries are
    committed; the gates, lists and rejections are run 3's alone.
19. **A second outage hit run 3; finished candidates keep their path.** On
    2026-12-05, about 00:00-02:10Z (ENOTFOUND), eight bridge calls hit the
    3,600 s timeout and were recorded as `ok: false`. Two were zod-isbn's:
    its closing-round judge (`afb69fd6`) and the instruction repair that
    followed it (`77be5d9c`). They stay failed in the ledger, so a replay
    follows the same path; the next judge (`04eb966d`) therefore saw an
    unchanged instruction. The other six were wave 2's round-0/1 attacks:
    ablator and breaker for or-flattens-union (`d88b3b97`, `65f2ee15`),
    openapi-discriminator (`e32046fa`, `43b75947`) and default-deep-clone
    (`c3546e59`, `262cf44b`). Once isbn finished, the forge was stopped by
    PID and the same command restarted in record mode at cap 5: finished
    candidates are skipped, and the drafts start again from their gates,
    with every answered call replayed and the failed wave-2 calls asked
    again. Candidates still unfinished at the cut-off are recorded as
    unfinished, not rejected.
20. **The forge was cut at 2026-12-05T05:56:55Z, before the planned
    14:30Z.** The user decided to stop it; from that moment no bridge
    request was dispatched or answered, and none was answered with `--error`
    (that would be stored as a failed call and replayed as one). The forge
    ran on until every unfinished candidate was blocked on an unanswered
    request (06:05:41Z) and was then stopped by PID at 06:06:14Z, so a
    replay stops each of those candidates at the same call: a ledger miss
    rejects only that candidate and the run goes on. At the cut-off, 8 slots
    stood as: shipped 4 (small-int-formats, record-key-count,
    pick-key-arrays, isbn); rejected 1 (flatten-full-path, G13, decision in
    Known limits); unfinished 3, each a draft under `work/` and in neither
    `tasks/` nor `rejected/`:
    - default-deep-clone: blocked on the round-1 breaker (`fadfaab3`);
      13 gates passed, G8 and G6 had failed in round 0.
    - or-flattens-union: blocked on the round-2 breaker (`3fcb266b`);
      13 gates passed, G8 and G12 had failed in the last round.
    - openapi-discriminator: blocked on the round-2 ablator (`8ee6c03e`);
      14 gates passed, G8 had failed in the last round.

    Their last gate verdicts are the forge's own and nothing was
    repaired by hand. The unfinished three are not evidence that the tasks
    cannot pass.

## Final verification

`make verify REPO=zod OUT=portability/zod` passed on 6 December 2026;
`portability/zod/evidence/verify.json` records each check. All package
hashes match, both lint modes pass, nop scores 0.0 and each reference
solution scores 1.0 three times. All tamper probes are blocked and the
cross-task check reports no violations or errors. Mutation scores are 1.0
with no timeouts counted as kills. The previously declared G5 failure for
pick-key-arrays remains declared; verification does not make it an
independent-solver success.

`make replay REPO=zod OUT=portability/zod` completed on 6 December: all
four shipped packages are byte-identical (`evidence/replay.json` under
the output root). The replay audit found no gate timeouts or candidate
crash files. This proves package reproducibility, not identical histories
for all eight candidates: the three originally unfinished candidates
stopped at missing ledger entries, two at an earlier judge call. The
missing keys and full run log are retained in `evidence/replay-audit.json`
and `evidence/replay.log` under the output root.

## Known limits

- **G13's name probe matches any identifier, local variables included.**
  `novelty_probes` turns a bare name into `\b<name>\b` over the source
  pathspecs. zod-flatten-full-path's setter listed `fullPath` (an option
  key), and `\bfullPath\b` matched the local variable `const fullPath =
  [...path, ...]` in `packages/zod/src/v3/helpers/parseUtil.ts:13-22`: 4 hits
  at the pin and 8 at upstream HEAD, while its other 3 probes found none.
  The candidate was rejected at G13 in the third forge run. The probe errs
  strict (a coincidental identifier blocks a new name; it never lets an
  existing feature through), and the gate was not changed during the run:
  that would loosen it mid-run and change results the replay must
  reproduce. Planned fix, after the run: match only declarations or
  exported names.

## Reported to the core (not changed here)

- Fixed on `adapter-core` d057513 after this adapter reported them:
  `_scoring.source_files` ignored `git ls-tree`'s rejection of pathspec
  magic (it returned no files for zod), `_scoring.under` ignored exclusions,
  `runner.source_text` printed the magic into prompts, and two stub tests
  assumed zod stays baseline-only. On a test merge of `adapter-zod` and
  `adapter-core` those tests pass and `source_files` lists 133 zod source
  files and no test file.
- Open: G7's first pass (120 s) also covers the full verifier, so a zod
  mutant that survives the quick pass counts as killed by timeout (decision
  17); the quick pass's `chmod -R a+rX "$APP_DIR"` costs 57 s in zod's image;
  every scenario gets `--memory 2g` (decision 3); sandbox containers are
  named `crucible-sc-<id>` for every repository; `templates/task.toml.j2`'s
  comment names click's pristine files; `base.init_git` leaves files zod's
  `.gitignore` hides (the tracked `packages/zod/package.json`) out of agent
  checkouts' baseline commit, harmless here because only `packages/zod/src`
  is mounted or diffed.
