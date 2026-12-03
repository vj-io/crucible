#!/bin/bash
# Harbor verifier entry point for Crucible zod tasks (vitest, the packages/zod
# project with its typecheck).
#
# Runs in the verifier container after the agent has finished. That container
# is built from tests/Dockerfile (pristine zod checkout, dependencies installed
# from the lockfile) and Harbor copies the agent's /app/packages/zod/src over
# it. In zod that directory also holds the upstream tests, so this script
# first restores every path an agent may not change.
#
# Defence in depth, because the code under test is untrusted:
#   1. reward.txt starts at 0.0 and only grade.py raises it (fail closed)
#   2. every test file, test helper and non-TypeScript file under the source
#      dir goes back to the pristine commit, untracked ones are removed, and
#      every tracked file outside it is restored too; then the hidden feature
#      tests and the canary are added
#   3. vitest runs as the unprivileged user "nobody" over a read-only checkout
#      (--configLoader runner: no config bundle is written next to a config),
#      so code under test can neither set its own reward nor rewrite a test
#   4. the typecheck runs first, before any project code has run; its report
#      is moved out of nobody's reach before the runtime pass starts
#   5. the tests directory (test lists, canary list) is closed to "nobody"
#      while vitest runs, and every process "nobody" left behind is killed
#      after each pass, before its report is copied
#   6. grade.py runs as root in a fresh process that never imports the
#      project, and requires every canary test to be reported as failed: one
#      fails at runtime, one only in the typecheck, so a typecheck that did
#      not finish (tsc out of memory reports no errors) scores 0.0
#   7. no network access and no installs at verify time
#
# The CRUCIBLE_* variables let the sandbox run this exact script.

set -u

LOG_DIR="${CRUCIBLE_LOG_DIR:-/logs/verifier}"
TESTS_DIR="${CRUCIBLE_TESTS_DIR:-/tests}"
APP_DIR="${CRUCIBLE_APP_DIR:-/app}"
PYTHON="${CRUCIBLE_PYTHON:-python3}"
SRC="packages/zod/src"
TEST_DIR="packages/zod/src/v4/classic/tests"
LOG="$LOG_DIR/vitest.log"

# Paths under $SRC that are not agent-editable source. Kept equal to
# TEST_GLOBS in crucible/adapters/zod_lang.py (a unit test compares them).
TEST_SPECS=(
  ":(glob)$SRC/**/*.test.*"
  ":(glob)$SRC/**/*.spec.*"
  ":(glob)$SRC/**/tests/**"
  ":(glob)$SRC/**/__tests__/**"
  ":(glob)$SRC/**/__snapshots__/**"
)
NOT_TS=("$SRC" ":(exclude,glob)$SRC/**/*.ts")
OUTSIDE=(. ":(exclude)$SRC")

mkdir -p "$LOG_DIR"
echo "0.0" > "$LOG_DIR/reward.txt"

cd "$APP_DIR" || { echo "missing $APP_DIR" > "$LOG_DIR/verifier_error.txt"; exit 0; }

RUN_AS=()
if [ "$(id -u)" = "0" ] && command -v runuser > /dev/null && id nobody > /dev/null 2>&1; then
  RUN_AS=(runuser -u nobody --)
  echo "vitest runs as: nobody" > "$LOG"
else
  echo "vitest runs as: $(id -un) (no privilege drop available)" > "$LOG"
fi

fail() {
  echo "verifier: $1" >> "$LOG"
  echo "$1" > "$LOG_DIR/verifier_error.txt"
  exit 0
}

# --- 2. pristine tests and configuration ---------------------------------------
# Source files are regular files: links and special files go first, so no
# restore below writes through a link. The copied-in tree gets root's
# ownership and no write bit for anyone else.
find "$SRC" ! -type f ! -type d -print -delete >> "$LOG" 2>&1
chown -R root:root "$SRC" && chmod -R u=rwX,go=rX "$SRC"
# Each group of pathspecs gets its own git call: an exclude pathspec applies
# to every pathspec of its call. zod's .gitignore hides package.json and
# compiled .js files under packages/zod, so those groups list ignored files
# too (the pristine source dir has none).
changes() {
  git status --porcelain --ignored --untracked-files=all -- "${TEST_SPECS[@]}"
  git status --porcelain --ignored --untracked-files=all -- "${NOT_TS[@]}"
  git status --porcelain --untracked-files=all -- "${OUTSIDE[@]}"
}
{
  echo "restore: agent changes outside the source files:"
  changes
} >> "$LOG" 2>&1
# Tracked files that differ from the commit (changed, deleted, replaced by
# a directory) are checked out again by name: `git checkout` refuses a
# pathspec that matches no file, and some of the globs match none.
restore() {
  git diff --name-only -z --no-renames HEAD -- "$@" | xargs -0 -r git checkout -q HEAD --
}
{
  git clean -fdxq -- "${TEST_SPECS[@]}"
  git clean -fdxq -- "${NOT_TS[@]}"
  restore "${TEST_SPECS[@]}"
  restore "${NOT_TS[@]}"
  restore "${OUTSIDE[@]}"
} >> "$LOG" 2>&1
left="$(changes 2>&1)"
[ -z "$left" ] || fail "not restored to the pristine commit: $left"

# Hidden feature tests and the tamper canary go next to the upstream tests.
cp "$TESTS_DIR"/*-feature.test.ts "$APP_DIR/$TEST_DIR/" || fail "no hidden tests in $TESTS_DIR"

# --- 3-5. two passes as nobody ---------------------------------------------------
REPORTS="$(mktemp -d)"  # root only: reports move here once a pass is over
chmod 700 "$REPORTS"

# tsc over the v4 tests needs about 0.9 GB of heap; leave the rest for vitest.
HEAP=3072
LIMIT="$(cat /sys/fs/cgroup/memory.max 2> /dev/null || echo max)"
case "$LIMIT" in
  '' | *[!0-9]*) ;;
  *) HEAP=$((LIMIT / 1048576 - 384)) ;;
esac
[ "$HEAP" -gt 3072 ] && HEAP=3072
[ "$HEAP" -lt 1024 ] && HEAP=1024

if [ "${#RUN_AS[@]}" -gt 0 ]; then
  chmod -R a+rX "$APP_DIR/$TEST_DIR"
  chmod go-w "$LOG_DIR" "$LOG_DIR/reward.txt"
  # The lists would tell code under test which tests to fake and which one
  # is the canary.
  chmod 700 "$TESTS_DIR"
fi

kill_leftovers() {
  if [ "${#RUN_AS[@]}" -gt 0 ]; then
    for _ in 1 2 3; do
      "${RUN_AS[@]}" "$PYTHON" -I -c 'import os, signal; os.kill(-1, signal.SIGKILL)' 2> /dev/null
    done
  fi
}

# run_pass <name> <vitest options...>: one vitest run; its JUnit report ends
# up in $REPORTS/<name>.xml, copied as root, never through a symlink.
run_pass() {
  local name="$1"
  shift
  local work
  work="$(mktemp -d)"
  [ "${#RUN_AS[@]}" -gt 0 ] && chown nobody "$work"
  echo "--- $name pass" >> "$LOG"
  "${RUN_AS[@]}" env \
    HOME="$work" \
    CI=1 \
    NODE_OPTIONS="--max-old-space-size=$HEAP" \
    pnpm exec vitest run \
      --project zod \
      --configLoader runner \
      "$@" \
      --reporter=junit \
      --outputFile.junit="$work/junit.xml" \
    >> "$LOG" 2>&1
  echo "vitest $name exit code: $?" >> "$LOG"
  # A process the tests started could rewrite the report after vitest exits.
  kill_leftovers
  if [ -f "$work/junit.xml" ] && [ ! -L "$work/junit.xml" ]; then
    cp "$work/junit.xml" "$REPORTS/$name.xml"
  fi
}

# The typecheck covers every v4 test file, upstream and hidden (the image's
# tsconfig.crucible.json); the runtime pass runs the whole project, v3 too.
[ -f "$APP_DIR/packages/zod/tsconfig.crucible.json" ] || fail "the image has no tsconfig.crucible.json"
run_pass typecheck --typecheck.only --typecheck.tsconfig=./tsconfig.crucible.json "$SRC/v4/"
run_pass runtime --typecheck.enabled=false
grep -q "heap out of memory" "$LOG" && echo "verifier: tsc ran out of memory" >> "$LOG"

# One report for grade.py: every testcase of both passes. A test id that
# appears in both keeps its worst status there (parser.py). Either report
# missing or unreadable: no junit.xml, so grade.py scores 0.0.
"$PYTHON" -I - "$REPORTS/typecheck.xml" "$REPORTS/runtime.xml" "$LOG_DIR/junit.xml" << 'EOF' >> "$LOG" 2>&1
import sys
import xml.etree.ElementTree as ET

*parts, out = sys.argv[1:]
merged = ET.Element("testsuites", name="vitest typecheck + runtime")
for path in parts:
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    merged.extend(suites)
ET.ElementTree(merged).write(out, encoding="utf-8", xml_declaration=True)
EOF

"$PYTHON" "$TESTS_DIR/grade.py" \
  --junit "$LOG_DIR/junit.xml" \
  --tests-dir "$TESTS_DIR" \
  --out "$LOG_DIR"

exit 0
