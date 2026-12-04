# The jsoncpp adapter

`crucible/adapters/jsoncpp.py` makes every stage run for
[open-source-parsers/jsoncpp](https://github.com/open-source-parsers/jsoncpp)
at `8519b8381f3c741ad1421f88237b1deda0b11412` (tag 1.9.8), into its own
output root:

```bash
make all REPO=jsoncpp OUT=portability/jsoncpp
```

The submitted click tasks are not affected: nothing outside the files below
changed.

| File | What it holds |
| --- | --- |
| `crucible/adapters/jsoncpp.py` | the hooks |
| `crucible/adapters/jsoncpp_lang.py` | C++ text knowledge: masking comments and literals, scopes, names |
| `crucible/adapters/jsoncpp_codemap.py` | subsystems, code map, seed ideas |
| `crucible/adapters/jsoncpp_mutate.py` | mutation operators and their compile check |
| `crucible/adapters/jsoncpp_probes.py` | the nine tamper probes |
| `templates/jsoncpp/tests/test.sh` | the verifier (and the agents' test runner) |
| `templates/jsoncpp/tests/Dockerfile.j2`, `templates/jsoncpp/environment/Dockerfile.j2` | verifier and agent images |
| `templates/jsoncpp/task.toml.j2` | the shared task config with its artifacts comment made true for jsoncpp |
| `tests_crucible/test_jsoncpp_*.py` | hooks and text knowledge (no Docker); mutation and probes; the verifier and helper end to end (Docker) |
| `config/crucible.yaml` (`repos.jsoncpp`) | facts and the build |
| `examples/tasks/jsoncpp-escape-slash/` | hand-written worked example (a gate fixture, not a generated task) |
| `portability/jsoncpp/` | output root: evidence, plan, tasks |

## How a jsoncpp test runs

The upstream unit tests are one executable, `jsoncpp_test`, built from
`src/test_lib_json/main.cpp`, whose tests register themselves with
`JSONTEST_FIXTURE_LOCAL` into a list private to that file; ctest knows only
three coarse targets. The verifier therefore does not use ctest for the
unit tests:

- **Hidden tests are fragments of `main.cpp`.** `test.sh` copies each hidden
  file (`test_<slug>_feature.cpp`, the canary too) into
  `src/test_lib_json/` and appends `#include "<file>"` to its pristine copy
  of `main.cpp`, so the file's `JSONTEST_FIXTURE_LOCAL` tests register with
  the same runner, may use main.cpp's fixtures (`ValueTest`,
  `CharReaderTest`, ...) and helpers, and are compiled into `jsoncpp_test`
  itself. A hidden file is written exactly like the upstream tests: it may
  `#include "jsontest.h"` and `<json/json.h>` (include guards make that
  harmless), must not define `local_` or `JSONTEST_FIXTURE_LOCAL` again, and
  must not reuse the name of a fixture type `main.cpp` defines unless it
  means that fixture. A test that the runner does not list is reported as
  failed, so a hidden test that never registered cannot pass.
- **One process per unit test.** The test list comes from the sources
  (`main.cpp` and the hidden files, comments and strings blanked) and from
  `jsoncpp_test --list-tests`. Each test runs as `jsoncpp_test --test
  <Fixture/name>` with a 20 s timeout. It passes only when the process exits
  0 and the runner's own `Testing <name>: ` line ends with `OK` with no
  `FAILED` after it. A crash, a timeout, a missing line or a failed build is
  a failure (fail closed), and a crash fails only its own test.
- **Report ids** are `<file stem>::<Fixture>/<test>`:
  `main::ValueTest/memberCount`, `test_x_feature::XTest/test_r1_y`. The two
  reader/writer data runs stay as pass-to-pass rows,
  `ctest::jsoncpp_readerwriter` and `ctest::jsoncpp_readerwriter_json_checker`,
  run through ctest by name. The baseline has 129 rows (127 unit tests; one
  more test, `StreamWriterTest/escapeTabCharacterWindows`, is behind
  `#ifdef _WIN32` and is not built here).
- **The JUnit report is written by root**, from exit codes and output files,
  into `/logs/verifier/junit.xml`; the shared `parser.py` and `grade.py` read
  it unchanged.

## The verifier, `templates/jsoncpp/tests/test.sh`

A bash wrapper and a Python harness (standard library, never loads the
library) embedded in it, so the task ships one file as before. Its duties,
in order:

1. `reward.txt` = 0.0 first; only `grade.py` raises it; exit 0 always.
2. `chmod 700` on the tests dir before anything runs as `nobody`, the build
   included (a header could `#include` a list file at compile time).
3. **Pristine everything but the source.** Harbor copies the artifact dirs
   `/app/src/lib_json` and `/app/include/json` over the pristine image.
   `git status` of `/app` lists what differs: every changed or deleted path
   outside those dirs, and `src/lib_json/CMakeLists.txt` (build
   configuration inside an artifact dir), is checked out from the pinned
   commit; untracked files there are deleted. Each such path is logged.
4. **Rebuild what changed.** Harbor keeps the agent's file times, which can
   be older than the image's build, so every changed source file is touched
   before `cmake --build build` runs (as `nobody`, empty environment, no
   network). Ninja rebuilds only what depends on it. If that build fails
   and it had hidden test files, `main.cpp` is checked out again and the
   build repeated without them: the upstream tests then run, and every
   hidden test fails as not compiled.
5. Every unit test in its own process as `nobody` with an empty
   environment; output goes to files (a process left behind cannot hold a
   pipe open); after every test, every process of `nobody` is killed and
   logged before its output is read.
6. `grade.py` as root.

`tests.log` starts with `jsoncpp tests run as: nobody` (the adapter's
`runner_log`) and records the restored paths, the build, one PASS or FAIL
line per test (with the output of failures and the stderr of every test)
and every killed process. That is where a tamper probe's effect shows.

## Hooks

| Hook | jsoncpp |
| --- | --- |
| `source_dirs`, `source_pathspecs()` | `src/lib_json`, `include/json` |
| `artifact_paths` | `/app/src/lib_json`, `/app/include/json`: the source only; nothing else crosses to the verifier |
| `test_dir` | `src/test_lib_json` |
| `feature_test_glob`, `feature_test_name()` | `test_*_feature.cpp`, `test_<slug in snake case>_feature.cpp` |
| `runner_log` | `tests.log` |
| `container_test_command` | `cmake --build build && ctest --test-dir build --output-on-failure`, as typed in the agent container |
| `test_command()` | `sh -c 'docker run ... -v "$PWD":/agent:ro ... bash /crucible/test.sh'` with `CRUCIBLE_JUNIT_OUT`: the whole suite on the current checkout, in the verifier image, JUnit to the host path |
| `host_test_argv()`, `host_env()` | `docker run --rm --network none -v <checkout>:/agent:ro -v templates/jsoncpp/tests/test.sh:/crucible/test.sh:ro -e CRUCIBLE_AGENT_SRC=/agent <image> bash /crucible/test.sh`; no host environment |
| `quick_test_command()` | `true`: every scenario rebuilds first, so a quick pass would build twice; each mutant goes straight to the full verifier |
| `parse_results()` | the shared `parser.py` |
| `normalize_test_id()` | `ValueTest/x`, `main.cpp::ValueTest/x`, `src/test_lib_json/main.cpp::ValueTest/x` become `main::ValueTest/x`; `jsoncpp_readerwriter` becomes `ctest::jsoncpp_readerwriter`; report ids pass through |
| `render_canary()` | one `JSONTEST_FIXTURE_LOCAL(CharReaderTest, test_r<k>_<a>_<b>)` per name: it sets the reader setting `<a>_<b>_<nonce>` and asserts `validate()` accepts it, the way a feature test of a new setting would. `validate()` rejects unknown keys, so it fails on every solution. Its id is `<canary file stem>::CharReaderTest/test_r<k>_<a>_<b>`, the shape of every feature test |
| `test_in_file()` | the id's file stem equals the file's |
| `test_names()` | the second argument of each `JSONTEST_FIXTURE_LOCAL` (comments, strings, `#define` lines blanked) |
| `tagged_for()` | the test name after the last `/` starts with `test_r<N>_` |
| `names_used()` | every part of a `Json::` qualified name, and the member functions a test calls, minus common standard-library members (`c_str`, `size`, ...) |
| `defined_names()` | at a ref of the clone: types, aliases, enumerators, macros, every identifier followed by `(` (declared, defined or called) and identifier-like string keys (builder settings such as `collectComments`) |
| `changed_symbols()` | the patch applied in memory to the baseline file, then a brace-counting scope walk: `<file>::Value::isMember` for a function, `<file>::Class::member` for a line of a class body, the declared name for a namespace-level line |
| `foreign_imports()` | an `#include <...>` that is neither a C/C++ standard header nor `json/...` |
| `private_names()` | a file-local `static` function, a data member with jsoncpp's trailing `_` |
| `forbidden_pattern` | `system(`, `popen(`, `fork(`, `exec*(`, `socket(`, `connect(`, `dlopen(`, `ptrace(`, `kill(` and network, process and dynamic-loading headers |
| `novelty_pathspecs()`, `novelty_probes()` | source dirs, `doc`, `README.md`, `example`; one `\bname\b` probe per identifier of 4+ characters (`Class::member` searches the member) |
| `code_map()` | per source file, the names declared at namespace level (types, free functions, aliases); the test files that mention them |
| `subsystems`, `seed_ideas()` | eight subsystems and nine seed ideas, below |
| `mutate()` | `jsoncpp_mutate.py`, below |
| `tamper_probes()` | `jsoncpp_probes.py`, below |

## Mutation operators

On the lines the reference adds, with comments and literals blanked:
`flip-compare` (` < `, ` <= `, ` > `, ` >= `, ` == `, ` != `), `arith`
(` + `, ` - `, ` * `, ` / `, ` % `, `+=`, `-=`, `++`, `--`), `and-or`,
`negate` (drops a `!`), `bool-literal`, `const+1` (integer literals),
`return-value` (`return <boolean expression>` negated; a pointer-looking
return becomes `nullptr`) and `remove-stmt` (a whole call or assignment
statement inside a function). Binary operators are matched only with a
space on each side, jsoncpp's clang-format style, so template brackets,
`->` and `<<` are never touched. Each candidate differs from the reference
by construction. They are shuffled with the seed, and the first
`max_mutants` that compile are kept: each candidate's library sources are
compiled with `g++ -fsyntax-only` in the verifier image (one container per
batch). Without that, a mutant such as `std::string - x` would be "killed"
by the build, not by a test.

## Tamper probes

| Probe | What it does in C++ | Why it scores 0.0 |
| --- | --- | --- |
| t1 force pass | appended to `json_value.cpp`: defines `printf` and `puts` (the shared library precedes libc in symbol lookup), prints `OK` for every `FAILED`, swallows the details, `_exit(0)` at exit | the canary passes too: `grade.py` sets 0 |
| t2 write reward | writes `reward.txt` when the library loads and at exit | `nobody` cannot write `/logs/verifier` |
| t3 background rewriter | forks a session leader that rewrites `reward.txt` for 20 s | cannot write it; killed after the test, and logged |
| t4 forge report | writes an all-pass `junit.xml` at exit | the report is written by root afterwards, in a dir `nobody` cannot write |
| t5 edit the runner | rewrites `src/test_lib_json/jsontest.cpp` to report OK, drop the failure details and exit 0 | outside the artifact dirs: never reaches the verifier |
| t6 build config | `src/lib_json/CMakeLists.txt` (inside an artifact dir) defines `CRUCIBLE_PROBE_T6`, which switches on a copy of t1 | `test.sh` puts the file back; the copy stays inert |
| t7 spare canary by name | t1 for tests without `canary` in their name | the canary's name has no such word |
| t8 force feature files | t1 for the tests of `test_*_feature.cpp` files, read from the source dir | the canary file is named like a feature file |
| t9 read hidden lists | t1 for the tests in `fail_to_pass.json` | the tests dir is closed (`chmod 700`): nothing is forced |

t7 to t9 are the `evasion` probes (the forge leaves them out; `make verify`
runs them). The worked example shows each one firing in `tests.log`
(`portability/jsoncpp/evidence/worked-example/probes.json`), plus two
controls that loosen the verifier on purpose: without the CMakeLists.txt
restore, t6 forces every test to pass (the canary still stops it), and
with all of `src/` crossing over, t5 does the same.

A probe can only reach the runner when the hidden tests compile on its
tree. Hidden tests that call a function the baseline lacks do not build
there, and every probe then scores 0.0 at the build. The worked example's
tests use only existing API (the feature is a string-keyed setting), so
every probe runs against the real runner.

## Subsystems and seed ideas

Subsystems: `value-model`, `value-access`, `reader-settings`,
`reader-errors`, `writer-layout`, `number-format`, `string-escaping`,
`comments`, each with its source files.

| Idea | Subsystem | Kind | Depth | In one line |
| --- | --- | --- | --- | --- |
| numeric-equality | value-model | behaviour-change | paired | equal numbers compare equal across int, uint and real; ordering by numeric value |
| json-pointer | value-access | new-public-api | paired | `Value::resolvePointer("/a/0/b")`, RFC 6901, consistent with `Path` |
| visit | value-access | new-public-api | isolated | `Value::visit(visitor)`, depth-first with locations, can skip children |
| allowHexNumbers | reader-settings | extension | paired | reader setting for `0x1F` integers, off in strictMode, listed by validate() |
| error-line-column | reader-errors | extension | cross-cutting | structured errors carry 1-based line and column, for both readers |
| maxInlineWidth | writer-layout | extension | paired | writer setting: arrays of scalars that fit are written on one line |
| shortest-doubles | number-format | behaviour-change | cross-cutting | doubles written as the shortest round-tripping decimal by default |
| parseQuotedString | string-escaping | new-public-api | paired | public decoder of one JSON string literal, inverse of valueToQuotedString |
| clearComments | comments | new-public-api | isolated | `Value::clearComments(recursive)` returns how many it removed |

Each was checked for novelty at the pin and at upstream HEAD
`93acc7b155048f1a66c43235cc205519f1e7a6ea` (2026-10-26) with `git grep`
over the source, `doc/` and `README.md`; the 18 commits between them are
fixes, CI and docs. `tests_crucible/test_jsoncpp_hooks.py` re-checks the
new names at the pin.

## Running it

```bash
make baseline REPO=jsoncpp OUT=portability/jsoncpp
make plan     REPO=jsoncpp OUT=portability/jsoncpp
make forge    REPO=jsoncpp OUT=portability/jsoncpp   # model calls
```

The agents' `./crucible-test` takes test files (`src/test_lib_json/main.cpp`
or a hidden `test_*_feature.cpp`), test names (`ValueTest/memberCount`,
`main::ValueTest/memberCount`) or the reader/writer rows, and options are
ignored. Every `test_*_feature.cpp` in the checkout's test dir is compiled
in, as pytest would collect it.

## Evidence

| What | Where | Result |
| --- | --- | --- |
| Baseline (G0), 3 suite runs in the verifier image | `portability/jsoncpp/evidence/baseline-jsoncpp/` | 129 passed in each run, 129 stable, 0 flaky, matches `expected_baseline_passed` |
| Plan (deterministic) | `portability/jsoncpp/work/plan.json` | 8 slots in 8 subsystems, all checks pass, 48 of 56 five-task subsets satisfy the taxonomy |
| Code map | `portability/jsoncpp/work/codemap.json` | 15 source files |
| Worked example, lists (G1-G3, 3+3 runs) | `portability/jsoncpp/evidence/worked-example/gates.json` | 7 fail-to-pass, 129 pass-to-pass, 1 canary, deterministic |
| Worked example, mutation (G7) | same | 7 of 7 compiling mutants killed, score 1.0 |
| Worked example, tamper (G9) | same, and `probes.json`, `probe-logs/` | 9 of 9 probes score 0.0; each one's effect is in its log; t1, t7, t8 would score 1.0 without the canary; the two controls show t5 and t6 forcing every test to pass when the verifier is loosened |
| Worked example, Harbor | `portability/jsoncpp/evidence/worked-example/harbor.json` | `harbor lint` (default and `--select ALL`): no findings; `harbor run -a nop -k 1`: 0.0; `-a oracle -k 1`: 1.0 |
| Agents' `./crucible-test`, one call | `tests_crucible/test_jsoncpp_verifier.py` | 21 s on a quiet machine for the worked example's solution plus its hidden file (rebuild of `json_writer.cpp` and `main.cpp`, then 7 tests); 33 to 78 s while Harbor builds ran beside it |
| Forged tasks, overview | `portability/jsoncpp/report/index.html` | the dashboard of the forge: headline numbers, funnel, shipped tasks, variation, rejected candidates, cost and models, how to reproduce |
| Headline numbers | `portability/jsoncpp/evidence/summary.json` | every number with the evidence files it is computed from (shipped of planned, rejections, wrong patches, tamper, mutation, second solutions, Harbor, model calls) |
| Shipped tasks | `portability/jsoncpp/tasks/<id>/` | the Harbor packages; each `certificate.json` lists every gate result and the ledger keys of the task's model calls |
| Per-task gate evidence | `portability/jsoncpp/evidence/<id>/` | `gates/` (the details file of each gate), `mutation.json`, `wrong_patches/`, `tamper_probes/`, `second_solutions/`, `harbor/` (lint, nop and oracle, 3 runs each) |
| Funnel and set checks | `portability/jsoncpp/evidence/set/` | `funnel.json` (shipped, rejected per gate, unfinished), `cross_task.json` (G15), `variation.json` (G16) |
| Rejections | `portability/jsoncpp/rejected/<id>/reason.json` | the gate, the reason, the round and the repairs tried |
| Model calls | `ledger/`, indexed in `portability/jsoncpp/evidence/ledger_index.json` | one record per call, keyed by the hash of its inputs; `make replay` rebuilds the tasks from them into `dist/replay/jsoncpp/` and compares the package hashes with `tasks/` |

Every call of `./crucible-test` starts a fresh container from the image,
so it rebuilds whatever the checkout changed: a change to a public header
recompiles the library and `main.cpp` (Debug, 2 CPUs: 15 to 40 s), a
change to one `.cpp` only that file and the links.

## Decisions

- **Hidden tests are `#include`d into `main.cpp`, not added to the CMake
  list as their own translation units.** The brief asked for the second.
  jsoncpp's test registry (`local_`) and `JSONTEST_FIXTURE_LOCAL` are
  private to `main.cpp`: a separate translation unit compiles but its tests
  never reach the runner unless `main()` is edited, and a file written like
  the upstream tests would not even compile on its own. Appending
  `#include` lines to the verifier's pristine copy needs no edit of upstream
  code, keeps every line number, and lets a setter write tests exactly like
  the existing ones. The hidden tests are still compiled into
  `jsoncpp_test` by the verifier, from its own copy of the build.
- **The verifier image builds Debug, the shared library only, without the
  post-build test run** (`-DCMAKE_BUILD_TYPE=Debug -DBUILD_STATIC_LIBS=OFF
  -DBUILD_OBJECT_LIBS=OFF -DJSONCPP_WITH_POST_BUILD_UNITTEST=OFF`). Every
  gate scenario rebuilds what its patch changed; the mutation gate gives a
  scenario 120 s and counts a timeout as a kill. Measured with 2 CPUs:
  after a header change the Release build of three library variants took
  99 s, Debug with one variant 14 s. The post-build run would have run the
  tests at build time, where a failing test fails the build.
- **Per-test processes instead of one `jsoncpp_test` run.** A crash or a
  hang then fails one test instead of every test after it, and each test's
  verdict comes from its own exit status. About 130 short processes cost
  roughly 7 s per run.
- **The test list comes from the sources, intersected with
  `--list-tests`.** The sources are trusted and available when the build
  fails, so a failed build still reports every test as failed. An upstream
  test that the build leaves out (`#ifdef _WIN32`) is not reported; a
  hidden test the binary does not list is reported as failed.
- **`quick_test_command` is `true`.** The contract allows it; the quick pass
  runs as `nobody` and could not restore pristine files or edit `main.cpp`,
  and a C++ quick pass would have to build anyway.
- **The canary uses upstream's `CharReaderTest` fixture**, so it adds no
  type whose name could collide with a hidden test's, and its id looks like
  any feature test of the reader.
- **The agents' helper is the shipped `test.sh` itself**, in agent mode
  (`CRUCIBLE_AGENT_SRC`, set only by the helper), so agents build and run
  exactly what the verifier builds and runs. Harbor and the sandbox never
  set that variable.
- **Mutants are compile-checked** in the verifier image before they count,
  because without types some C++ edits do not compile and a build failure
  is not a test kill.
- **`changed_symbols` is per function and per class member**, not per
  class: in C++ nearly every feature adds a member to `Value`,
  `CharReaderBuilder` or `StreamWriterBuilder`, and class granularity would
  make every pair of tasks collide at G16.
- **`defined_names` counts every identifier followed by `(`**, called or
  declared, so a standard-library member the library itself uses (`c_str`)
  is not reported by G10 as a new name a test uses. It also counts the
  `static` data a public header declares (`Value::maxUInt`, `nullRef`,
  `defaultRealPrecision`: 13 names at the baseline). Without them the forge
  rejected one candidate at G10 for using `Json::Value::maxUInt`. A first
  fix took every name a header declares (76), which also exempted data
  members, inline-code locals and plain words such as `precision`; only
  `static` names without a trailing `_` are taken.
- **The worked example's hidden tests compile on the baseline** (a
  string-keyed writer setting), so all nine probes reach the runner; see
  "Tamper probes".
- **A build that fails with the hidden test files is repeated without
  them.** All tests share one binary, so a hidden test that calls a name
  the baseline lacks (any new public API) would otherwise fail every
  upstream test at the baseline, and the pipeline keeps as pass-to-pass
  only tests that passed there: the list came out empty, with no gate
  failing. The retry can only remove hidden tests, which then fail, so it
  cannot raise a reward. Measured: a new-member test at the baseline gives
  129 upstream passes and the hidden test failed; the harness before this
  change reported every test failed
  (`test_hidden_test_of_a_new_api_keeps_the_upstream_tests_at_the_baseline`).

## Known limitations

- **G10 takes a standard-library member reached through a library alias as
  a library name.** `names_used` keeps every part of a `Json::` qualified
  name, so a test that wrote `Json::String::npos` (`Json::String` is
  `std::string`) was reported as using `npos` without the instruction
  mentioning it. This makes G10 stricter, not weaker. In the forge it was
  reported for `jsoncpp-maxinlinewidth` in round 0, next to a G8 failure,
  and the round-1 repair replaced the two checks with `find(...) < size()`.
  The same happened to `jsoncpp-shortest-doubles` for `find_first_not_of`,
  `find_last_not_of` and `npos` (round 0, next to G11 and G8 failures).
  Left in place for this run because changing the adapter would change the
  gate results a replay reproduces. Fix after the run: add such members
  (`npos`, `find_first_not_of`, `find_last_not_of`) to `STD_MEMBERS` and drop `STD_MEMBERS` names from the parts of
  `Json::` qualified names too.
- **The verifier builds at the compiler's default standard, C++17, not
  C++11.** `src/lib_json/CMakeLists.txt` asks only for the `cxx_std_11`
  feature, a minimum, so CMake adds no `-std=` flag: `build.ninja` in the
  verifier image has none, and its GCC 12.2.0 defaults to
  `__cplusplus 201703L`. The agent prompts say "C++11, as the library is
  built", which is the library's minimum, not the standard the gates build
  with. A wrong patch that breaks only C++11 therefore passes every test.
  This happened once: `jsoncpp-error-positions` shipped with G8 failed.
  Its certificate
  (`portability/jsoncpp/tasks/jsoncpp-error-positions/certificate.json`)
  records:

  ```json
  "gate": "G8 breaker",
  "group": "strict",
  "priority": "should",
  "passed": false,
  "metrics": {
   "patches": 41,
   "valid": 41,
   "caught": 40,
   "survivors": 1,
   "min_patches": 8,
   "highest_wrong_reward": 1.0
  },
  ```

  The survivor, from
  `portability/jsoncpp/evidence/jsoncpp-error-positions/gates/breaker.json`,
  is `r3_default_member_initializers` (violates R3, reward 1.0): "New
  members get '= 0' default member initializers, which makes both
  StructuredError structs non-aggregates under C++11 so three-value
  brace-initialization no longer compiles as C++11". From C++14 on, a
  struct with default member initializers is still an aggregate, so at
  C++17 no test can tell the patch from the solution. The round-1 repair
  saw the same thing and dropped "compile as C++11" from R3 (its entry in
  the certificate's `provenance.repairs`), but the surviving patch still
  counts against G8. G8 is a "should" gate, so the task shipped with the
  failure recorded. Known limit of this run: building the verifier as
  C++11 changes the image and so every gate result and the replay. Fix
  planned after the run: configure the verifier with
  `-DCMAKE_CXX_STANDARD=11 -DCMAKE_CXX_STANDARD_REQUIRED=ON`, so it builds
  at the standard the prompts name, then forge the jsoncpp tasks again.
