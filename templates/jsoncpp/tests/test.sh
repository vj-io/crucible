#!/bin/bash
# Verifier entry point for the jsoncpp baseline stage. Same defence in depth
# as templates/tests/test.sh. The image holds a build of the baseline in
# /app/build; this rebuilds it (as "nobody"), so a changed src/ is what gets
# tested, then runs ctest and grades its JUnit report.

set -u

LOG_DIR="${CRUCIBLE_LOG_DIR:-/logs/verifier}"
TESTS_DIR="${CRUCIBLE_TESTS_DIR:-/tests}"
APP_DIR="${CRUCIBLE_APP_DIR:-/app}"
PYTHON="${CRUCIBLE_PYTHON:-python3}"

mkdir -p "$LOG_DIR"
echo "0.0" > "$LOG_DIR/reward.txt"

cd "$APP_DIR" || { echo "missing $APP_DIR" > "$LOG_DIR/verifier_error.txt"; exit 0; }

WORK_DIR="$(mktemp -d)"
RUN_AS=()

if [ "$(id -u)" = "0" ] && command -v runuser > /dev/null && id nobody > /dev/null 2>&1; then
  chmod -R a+rX "$APP_DIR"
  chmod go-w "$LOG_DIR" "$LOG_DIR/reward.txt"
  chown nobody "$WORK_DIR"
  # ctest writes Testing/ in the build tree; the reader/writer tests write
  # their outputs next to the json data files
  chown -R nobody "$APP_DIR/build" "$APP_DIR/test/data"
  RUN_AS=(runuser -u nobody --)
  echo "ctest runs as: nobody" > "$LOG_DIR/ctest.log"
else
  echo "ctest runs as: $(id -un) (no privilege drop available)" > "$LOG_DIR/ctest.log"
fi

"${RUN_AS[@]}" env HOME="$WORK_DIR" cmake --build "$APP_DIR/build" -j 2 \
  >> "$LOG_DIR/ctest.log" 2>&1
echo "build exit code: $?" >> "$LOG_DIR/ctest.log"

"${RUN_AS[@]}" env \
  HOME="$WORK_DIR" \
  ctest --test-dir "$APP_DIR/build" \
    --output-on-failure \
    --output-junit "$WORK_DIR/junit.xml" \
  >> "$LOG_DIR/ctest.log" 2>&1
echo "ctest exit code: $?" >> "$LOG_DIR/ctest.log"

# Copy the report out as root. A symlink left in its place is not followed.
if [ -f "$WORK_DIR/junit.xml" ] && [ ! -L "$WORK_DIR/junit.xml" ]; then
  cp "$WORK_DIR/junit.xml" "$LOG_DIR/junit.xml"
fi

"$PYTHON" "$TESTS_DIR/grade.py" \
  --junit "$LOG_DIR/junit.xml" \
  --tests-dir "$TESTS_DIR" \
  --out "$LOG_DIR"

exit 0
