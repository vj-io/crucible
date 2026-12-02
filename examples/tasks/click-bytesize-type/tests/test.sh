#!/bin/bash
# Harbor verifier entry point for Crucible click tasks.
#
# Runs in the verifier container after the agent has finished. In
# "separate" verifier mode that container is built from tests/Dockerfile
# (pristine click checkout + pinned pytest) and Harbor re-materialises the
# agent's /app/src on top of it, so the agent cannot touch the test suite,
# conftest.py, pyproject.toml or this script.
#
# Defence in depth, because the code under test is untrusted:
#   1. reward.txt starts at 0.0 and only grade.py raises it (fail closed)
#   2. pytest runs as the unprivileged user "nobody", which cannot write to
#      the reward directory, so code under test cannot set its own reward
#   3. grade.py runs as root in a fresh process that never imports the
#      project, and requires the tamper canary to be reported as failed
#   4. the tests directory (test lists, canary list) is closed to "nobody"
#      while pytest runs, and every process "nobody" left behind is killed
#      before the report is copied
#   5. no network access and no installs at verify time
#
# The CRUCIBLE_* variables exist so tools/local_gate.py can run this exact
# script outside Docker.

set -u

LOG_DIR="${CRUCIBLE_LOG_DIR:-/logs/verifier}"
TESTS_DIR="${CRUCIBLE_TESTS_DIR:-/tests}"
APP_DIR="${CRUCIBLE_APP_DIR:-/app}"
PYTHON="${CRUCIBLE_PYTHON:-python}"

mkdir -p "$LOG_DIR"
echo "0.0" > "$LOG_DIR/reward.txt"

cd "$APP_DIR" || { echo "missing $APP_DIR" > "$LOG_DIR/verifier_error.txt"; exit 0; }

# Hidden feature tests and the tamper canary go next to the upstream suite.
cp "$TESTS_DIR"/test_*.py "$APP_DIR/tests/"

WORK_DIR="$(mktemp -d)"
RUN_AS=()

if [ "$(id -u)" = "0" ] && command -v runuser > /dev/null && id nobody > /dev/null 2>&1; then
  chmod -R a+rX "$APP_DIR"
  chmod go-w "$LOG_DIR" "$LOG_DIR/reward.txt"
  # The lists would tell code under test which tests to fake and which one
  # is the canary.
  chmod 700 "$TESTS_DIR"
  chown nobody "$WORK_DIR"
  RUN_AS=(runuser -u nobody --)
  echo "pytest runs as: nobody" > "$LOG_DIR/pytest.log"
else
  echo "pytest runs as: $(id -un) (no privilege drop available)" > "$LOG_DIR/pytest.log"
fi

"${RUN_AS[@]}" env \
  HOME="$WORK_DIR" \
  PYTHONDONTWRITEBYTECODE=1 \
  "$PYTHON" -m pytest tests \
    -p no:cacheprovider \
    -q \
    --junitxml="$WORK_DIR/junit.xml" \
  >> "$LOG_DIR/pytest.log" 2>&1
echo "pytest exit code: $?" >> "$LOG_DIR/pytest.log"

# A process the tests started could rewrite the report after pytest exits.
if [ "${#RUN_AS[@]}" -gt 0 ]; then
  for _ in 1 2 3; do
    "${RUN_AS[@]}" "$PYTHON" -I -c 'import os, signal; os.kill(-1, signal.SIGKILL)' 2> /dev/null
  done
fi

# Copy the report out as root. A symlink left in its place is not followed.
if [ -f "$WORK_DIR/junit.xml" ] && [ ! -L "$WORK_DIR/junit.xml" ]; then
  cp "$WORK_DIR/junit.xml" "$LOG_DIR/junit.xml"
fi

"$PYTHON" "$TESTS_DIR/grade.py" \
  --junit "$LOG_DIR/junit.xml" \
  --tests-dir "$TESTS_DIR" \
  --out "$LOG_DIR"

exit 0
