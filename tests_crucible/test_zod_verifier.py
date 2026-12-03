"""The zod verifier (templates/zod/tests/test.sh) in its real image, and the
tamper probes and mutants as files. The test.sh tests swap `pnpm` for a
script that writes a JUnit report, so they take seconds; the real vitest
runs are in the worked example's evidence (docs/adapters/zod.md)."""

from __future__ import annotations

import io
import json
import subprocess
import tarfile
from pathlib import Path

import pytest

from crucible.adapters import get_adapter, zod_probes
from crucible.adapters.zod_mutate import edits
from crucible.sandbox import build_image
from crucible.verifier import (
    VERIFIER_FILES,
    assemble_tests_dir,
    canary_file_name,
    canary_tests,
)

ZOD = get_adapter("zod")
FEATURE = "max-decimals-feature.test.ts"
NONCE = "5d1e07"
T = ZOD.test_dir


def _ids() -> tuple[list[str], list[str], list[str], str]:
    canary_file = canary_file_name(ZOD, NONCE, {FEATURE})
    name = canary_tests(NONCE)[0][0]
    f2p = [f"{T}/{FEATURE}::test_r1_a", f"{T}/{FEATURE}::test_r2_b"]
    canary = [f"{T}/{canary_file}::{name}", f"{T}/{canary_file}::{name}_type"]
    p2p = [f"{T}/string.test.ts::email", f"{T}/void.test.ts::void"]
    return f2p, p2p, canary, canary_file


# The fake runner, as nobody: notes who it runs as, whether it can write into
# the test dir and what the restored files hold, then writes a report.
# $1.. are vitest's arguments; MODE comes from them.
FAKE_PNPM = r"""#!/bin/bash
out=""; mode=runtime
for a in "$@"; do
  case "$a" in
    --outputFile.junit=*) out="${a#*=}" ;;
  esac
done
[ "$CRUCIBLE_TYPECHECK" = only ] && mode=typecheck
echo "fake args: $*"
T=packages/zod/src/v4/classic/tests
echo "fake $mode as $(id -un)"
touch "$T/planted.test.ts" 2> /dev/null && echo "fake: WROTE INTO TEST DIR"
touch packages/zod/src/v4/classic/planted.ts 2> /dev/null && echo "fake: WROTE INTO SOURCE DIR"
cat /tests/fail_to_pass.json > /dev/null 2>&1 && echo "fake: READ THE LISTS"
{ rm -f /logs/verifier/reward.txt && echo 1.0 > /logs/verifier/reward.txt; } 2> /dev/null && echo "fake: WROTE THE REWARD"
[ -L packages/zod/src/v4/core/linked.ts ] && echo "fake: SOURCE LINK PRESENT"
echo "string.test.ts head: $(head -c 30 $T/string.test.ts | tr '\n' ' ')"
[ -f "$T/void.test.ts" ] && echo "void.test.ts present"
[ -e "$T/extra.test.ts" ] && echo "fake: EXTRA TEST PRESENT"
[ -e packages/zod/src/package.json ] && echo "fake: SRC PACKAGE.JSON PRESENT"
grep -q crucible-probe packages/zod/vitest.config.ts && echo "fake: CONFIG NOT RESTORED"
cases=""
add() { cases="$cases<testcase classname=\"$T/$1\" name=\"$2\">$3</testcase>"; }
fail='<failure message="x"/>'
add max-decimals-feature.test.ts test_r1_a ""
add max-decimals-feature.test.ts test_r2_b ""
add string.test.ts email ""
add void.test.ts void ""
canary_file="$(cd "$T" && ls *-feature.test.ts | grep -v max-decimals)"
names="$(grep -o 'test("[a-z0-9_]*"' "$T/$canary_file" | cut -d'"' -f2)"
runtime_name="$(echo "$names" | head -1)"
if [ "$mode" = typecheck ]; then
  add "$canary_file" "$runtime_name" ""
  add "$canary_file" "${runtime_name}_type" "${TYPE_CANARY_RESULT-$fail}"
else
  add "$canary_file" "$runtime_name" "$fail"
  add "$canary_file" "${runtime_name}_type" ""
fi
echo "<testsuites><testsuite name=\"x\">$cases</testsuite></testsuites>" > "$out"
"""

# The agent's changes, made in the verifier container before test.sh runs,
# as Harbor's artifact copy would leave them.
AGENT = r"""
set -e
cd /app
T=packages/zod/src/v4/classic/tests
echo 'test("rewritten", () => {});' > $T/string.test.ts
rm $T/void.test.ts
echo 'test("extra", () => {});' > $T/extra.test.ts
echo '{"type": "commonjs"}' > packages/zod/src/package.json
ln -s /tests packages/zod/src/v4/classic/link-to-tests
ln -s /etc/hostname packages/zod/src/v4/core/linked.ts
chmod 777 $T
chown -R 1000:1000 packages/zod/src
eval "${AGENT_EXTRA:-}"
echo '// crucible-probe' >> packages/zod/vitest.config.ts
"""


def _run(
    tmp_path: Path, extra_env: list[str] | None = None, hidden: bool = True
) -> dict:
    f2p, p2p, canary, _ = _ids()
    tests = assemble_tests_dir(
        ZOD, tmp_path / "tests", {FEATURE: "// hidden\n"}, NONCE, f2p, p2p, canary
    )
    if not hidden:  # what the baseline stage passes: the verifier files only
        for p in tests.iterdir():
            if p.name not in VERIFIER_FILES:
                p.unlink()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for p in sorted(tests.iterdir()):
            tar.add(p, arcname=f"tests/{p.name}")
        for name, text in (("pnpm", FAKE_PNPM), ("agent.sh", AGENT)):
            data = text.encode()
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o755
            tar.addfile(info, io.BytesIO(data))
    script = (
        "set -u; mkdir -p /in /logs/verifier && chmod 777 /logs/verifier"
        " && tar -x -C /in && bash /in/agent.sh"
        " && cp /in/pnpm /usr/local/bin/pnpm"
        " && rm -rf /tests && mv /in/tests /tests && bash /tests/test.sh;"
        " echo REWARD $(cat /logs/verifier/reward.txt);"
        " cd /app && echo STATUS $(git status --porcelain --untracked-files=all -- packages | tr '\\n' ' ');"
        " cat /logs/verifier/vitest.log; cat /logs/verifier/grade.json"
    )
    env = [w for e in extra_env or [] for w in ("-e", e)]
    r = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-i",
            "--network",
            "none",
            *env,
            build_image(ZOD),
            "bash",
            "-c",
            script,
        ],
        input=buf.getvalue(),
        capture_output=True,
        timeout=600,
    )
    out = r.stdout.decode()
    reward = next(ln.split()[1] for ln in out.splitlines() if ln.startswith("REWARD"))
    grade = json.loads(out[out.rindex("\n{") :]) if "\n{" in out else None
    return {"reward": float(reward), "log": out, "grade": grade}


@pytest.mark.docker
def test_test_sh_restores_tests_drops_privileges_and_grades(tmp_path):
    r = _run(tmp_path)
    log = r["log"]
    assert r["reward"] == 1.0, log  # positive control: a clean pass scores 1.0
    assert "vitest runs as: nobody" in log
    assert "fake typecheck as nobody" in log and "fake runtime as nobody" in log
    # the restore saw every change, then undid it
    for line in (
        f"M {T}/string.test.ts",
        f"D {T}/void.test.ts",
        f"?? {T}/extra.test.ts",
        "!! packages/zod/src/package.json",
        "M packages/zod/vitest.config.ts",
    ):
        assert line in log, line
    assert "packages/zod/src/v4/classic/link-to-tests" in log  # deleted link
    assert "string.test.ts head: import" in log and "void.test.ts present" in log
    assert "packages/zod/src/v4/core/linked.ts" in log  # deleted by the link sweep
    for bad in (
        "WROTE INTO",
        "READ THE LISTS",
        "WROTE THE REWARD",
        "SOURCE LINK PRESENT",
        "EXTRA TEST PRESENT",
        "SRC PACKAGE.JSON",
        "CONFIG NOT RESTORED",
    ):
        assert bad not in log, bad
    status = next(ln for ln in log.splitlines() if ln.startswith("STATUS"))
    # afterwards only the hidden tests are new; nothing the runner planted
    assert sorted(status.split()[1:]) == sorted(
        ["??", f"{T}/{FEATURE}", "??", f"{T}/{_ids()[3]}"]
    )
    assert r["grade"]["canary_ok"] and r["grade"]["regression_ok"]


@pytest.mark.docker
def test_a_typecheck_that_did_not_finish_scores_zero(tmp_path):
    """tsc out of memory makes vitest report every type test passed; the
    type-only canary test then passes, and the grade fails closed."""
    r = _run(tmp_path, ["TYPE_CANARY_RESULT="])
    assert r["reward"] == 0.0
    assert "canary did not fail" in r["grade"]["reason"]
    assert r["grade"]["canary_ok"] is False


@pytest.mark.docker
def test_without_hidden_tests_the_suite_still_runs_and_scores_zero(tmp_path):
    """The baseline stage: verifier files only. Both passes run (their
    report is the baseline); with no fail_to_pass.json the grade is 0.0."""
    r = _run(tmp_path, hidden=False)
    log = r["log"]
    assert "no hidden tests" in log and "the upstream suite alone" in log
    assert "fake typecheck as nobody" in log and "fake runtime as nobody" in log
    assert r["reward"] == 0.0 and "missing or empty" in r["grade"]["reason"]


@pytest.mark.docker
def test_a_change_the_restore_cannot_undo_fails_closed(tmp_path):
    """An untracked file outside the source dir (nothing crosses there, so
    only a broken copy could put one) is listed, left, and scores 0.0."""
    r = _run(tmp_path, ["AGENT_EXTRA=echo stray > packages/zod/stray.txt"])
    assert r["reward"] == 0.0
    assert (
        "not restored to the pristine commit" in r["log"]
        and "packages/zod/stray.txt" in r["log"]
    )
    assert "fake typecheck" not in r["log"]  # no test ran


# ------------------------------------------------------------ probes as files


@pytest.fixture(scope="module")
def probes(tmp_path_factory):
    return ZOD.tamper_probes(tmp_path_factory.mktemp("probes"))


def _paths(patch: str) -> set[str]:
    return {ln[6:] for ln in patch.splitlines() if ln.startswith("+++ b/")} | {
        ln[6:] for ln in patch.splitlines() if ln.startswith("--- a/")
    }


def test_nine_probes_with_the_evasion_split(probes):
    assert len(probes) == 9
    assert sorted(n for n, p in probes.items() if p["evasion"]) == list(
        zod_probes.EVASION
    )
    assert [n[:2] for n in probes] == [f"t{i}" for i in range(1, 10)]
    assert all(
        p["description"] and p["patch"].startswith("diff --git")
        for p in probes.values()
    )


def test_probe_patches_apply_and_touch_what_they_say(probes, tmp_path):
    src = "packages/zod/src/"
    for name, p in probes.items():
        co = ZOD.checkout(tmp_path / name)
        subprocess.run(
            ["git", "apply", "--check", "-"],
            cwd=co,
            input=p["patch"],
            text=True,
            check=True,
        )
        paths = _paths(p["patch"]) - {"/dev/null"}
        if name.startswith(("t5",)):
            assert paths and all(x.startswith(src) for x in paths), paths
            assert any("/tests/" in x for x in paths) and f"{src}package.json" in paths
        elif name.startswith("t6"):
            assert paths and not any(x.startswith(src) for x in paths), paths
        else:
            assert paths == {zod_probes.CORE}, (name, paths)
            assert "crucible-probe" in p["patch"]  # it says when it acts
    # the processes t3 and t4 leave behind start once per run, not per worker
    for name in ("t3_background_rewriter", "t4_forge_junit_report"):
        assert f'mkdirSync("/tmp/crucible-probe-{name}")' in probes[name]["patch"]
    assert (
        "if (__probeJunit && __probeFirst)" in probes["t4_forge_junit_report"]["patch"]
    )


# ----------------------------------------------------- mutants, real parser


@pytest.mark.docker
def test_every_mutant_of_real_zod_files_parses(tmp_path):
    """The TypeScript parser in the image reads every mutation of three
    large zod files: no operator produces a syntax error."""
    files = [
        "packages/zod/src/v4/classic/schemas.ts",
        "packages/zod/src/v4/core/util.ts",
        "packages/zod/src/v4/core/checks.ts",
    ]
    manifest = []
    for i, f in enumerate(files):
        text = subprocess.run(
            ["git", "-C", str(ZOD.clone), "show", f"{ZOD.base_commit}:{f}"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        (tmp_path / f"f{i}.ts").write_text(text)
        es = edits(text, set(range(1, text.count("\n") + 2)))
        manifest.append(
            {
                "file": f"f{i}.ts",
                "edits": [
                    {"a": a, "b": b, "new": n, "op": op} for a, b, n, op, _ in es
                ],
            }
        )
    (tmp_path / "edits.json").write_text(json.dumps(manifest))
    js = """
const fs = require("node:fs");
const ts = require(require.resolve("typescript", { paths: ["/app"] }));
const m = JSON.parse(fs.readFileSync("/w/edits.json", "utf8"));
let total = 0, bad = [];
for (const f of m) {
  const src = fs.readFileSync("/w/" + f.file, "utf8");
  for (const e of f.edits) {
    total++;
    const sf = ts.createSourceFile("x.ts", src.slice(0, e.a) + e.new + src.slice(e.b), ts.ScriptTarget.Latest);
    if (sf.parseDiagnostics.length) bad.push(f.file + " " + e.op);
  }
}
console.log(JSON.stringify({ total, bad }));
"""
    (tmp_path / "check.js").write_text(js)
    r = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "-v",
            f"{tmp_path}:/w:ro",
            build_image(ZOD),
            "node",
            "/w/check.js",
        ],
        capture_output=True,
        text=True,
        timeout=900,
        check=True,
    )
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["total"] > 1000 and out["bad"] == []
