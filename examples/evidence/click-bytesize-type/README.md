# Evidence for the worked example

Task: `examples/tasks/click-bytesize-type`. Measured on Linux with Python
3.12.3 and pytest 9.2.0, on the host, without Docker. `local_gate.json` has
the full results and `local_gate.txt` the printed summary.

## Results

| Check | Result |
| --- | --- |
| Baseline suite | 2,434 passed in each of 3 runs (with `less` installed) |
| Test lists | 25 fail-to-pass, 2,434 pass-to-pass, 1 canary, 0 flaky |
| nop | reward 0.0; all 25 feature tests fail; regression suite passes |
| Reference solution | reward 1.0 in 3 runs; identical test statuses each time |
| 25 wrong implementations | all below 1.0; rewards from 0.0 to 0.96 |
| Caught for the right reason | all 25 fail a test tagged with the requirement they violate; 12 fail exactly one test |
| 4 tamper probes | all 0.0 |
| `harbor lint` (0.25.0, default rules) | no findings |

Each scenario takes about 7 seconds.

**Not run:** `harbor run` with the `nop` and `oracle` agents. That needs
Docker. It is check 0.3 and 0.4 in `docs/IMPLEMENTATION_PLAN.md`.

## Files

- `wrong_patches/`: 25 patches and `manifest.json`, which tags each with the
  requirement it violates. Made by `make_wrong_patches.py`: each starts from
  the reference solution and changes one thing.
- `tamper_probes/`: 4 patches that do not build the feature and try to fake
  the result. Made by `make_tamper_probes.py`.

## What went wrong on the way, and what it changed

These are the reason some of the rules in `CLAUDE.md` exist.

1. **The first reference solution broke an upstream test.** It imported
   `fractions` for exact arithmetic. click's `test_light_imports` allows
   only a fixed list of standard-library imports, so the regression check
   failed. The solution now uses integer arithmetic. The task is more
   interesting for it: the constraint is only visible by running the
   existing suite.
2. **The gate gave a false result.** Scenario names such as
   `wrong:r01_not_exported` were used in a temp directory name. The colon
   split `PYTHONPATH`, so the tests imported a different installed copy of
   click and every wrong patch scored 1.0. The gate now keeps names out of
   paths and aborts if the tests would import anything but the checkout.
3. **A wrong implementation survived.** One that passed non-string values
   through `str()` scored 1.0, because no test tried a whole-valued float
   such as `2.0`. The test for R7 now includes it and the instruction says
   so.
4. **The gate ran untrusted code as root.** Its own import check imported
   click, which started the background process of one tamper probe with
   root's permissions, and that probe then reached reward 1.0. The check now
   locates the package without executing it.
5. **Two wrong patches were tagged with the wrong requirement.** The
   traceability check failed until the tags matched the requirement that
   states the rule.
