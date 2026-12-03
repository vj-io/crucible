# jsoncpp-escape-slash: a hand-written worked example

This is a regression fixture for the jsoncpp adapter's gates, written by
hand, not a task the pipeline generated: the instruction, the hidden tests
(`tests/test_escape_slash_feature.cpp`) and the reference solution
(`solution/solution.patch`) were written for it, and everything else in this
directory (`task.toml`, both Dockerfiles, `tests/test.sh`, `grade.py`,
`parser.py`, the canary and the three test lists) was rendered by the
pipeline's own `crucible.stages.lists.derive_lists` and
`crucible.stages.package.package_one` from those three files. It is not one
of the submitted tasks and is not under `tasks/`.

Its hidden tests use only the existing API (the setting is a string key),
so they compile on the baseline and fail there at run time. That is what
lets every tamper probe reach the test runner: a task whose tests call a
new function does not build on the baseline, and every probe then scores
0.0 at the build.

Regenerate it and run its gates (Docker; no model calls):

```bash
.venv/bin/python portability/jsoncpp/evidence/worked-example/run_gates.py
```

The results, quoted in the adapter report, are in
`portability/jsoncpp/evidence/worked-example/`.
