# Worked example: zod `maxDecimals` (regression fixture)

A hand-written task for the zod adapter: `z.number().maxDecimals(max)`. It
is a fixture for testing the gates on zod, in the role
`examples/tasks/click-bytesize-type` plays for click. It was **not**
produced by the pipeline and is not one of the submitted tasks.

Written by hand: `instruction.md`, the hidden tests
`tests/max-decimals-feature.test.ts` (runtime and type assertions) and the
reference patch `solution/solution.patch` (21 added lines in
`packages/zod/src/v4/classic/schemas.ts`).

Derived by the pipeline's own stages (`python -m crucible.adapters.zod_example lists`):
the test lists (`fail_to_pass.json`, `pass_to_pass.json`, `canary.json`),
the canary file, the verifier files and both Dockerfiles, `task.toml` and
`solve.sh`, exactly as the package stage writes them.

Re-run the gates on it (Docker only, no model call):

```bash
.venv/bin/python -m crucible.adapters.zod_example pregate
.venv/bin/python -m crucible.adapters.zod_example mutation
.venv/bin/python -m crucible.adapters.zod_example tamper
.venv/bin/python -m crucible.adapters.zod_example harbor
```

Results go to `portability/zod/evidence/example-zod-max-decimals/`.
`docs/adapters/zod.md` quotes them.
