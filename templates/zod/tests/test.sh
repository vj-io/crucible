#!/bin/bash
# Verifier entry point for the zod baseline stage. Same defence in depth as
# templates/tests/test.sh (fail-closed reward, suite runs as "nobody", grade.py
# runs as root and never imports the project); only the runner differs.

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
  # vite writes a temporary bundle of each vitest config next to it, so every
  # source directory (not the files in it) must be writable; node_modules is
  # skipped, except for the vite and vitest caches.
  find "$APP_DIR" -name node_modules -prune -o -type d -exec chown nobody {} +
  mkdir -p "$APP_DIR/node_modules/.vite" "$APP_DIR/node_modules/.vitest"
  chown -R nobody "$APP_DIR/node_modules/.vite" "$APP_DIR/node_modules/.vitest"
  RUN_AS=(runuser -u nobody --)
  echo "vitest runs as: nobody" > "$LOG_DIR/vitest.log"
else
  echo "vitest runs as: $(id -un) (no privilege drop available)" > "$LOG_DIR/vitest.log"
fi

"${RUN_AS[@]}" env \
  HOME="$WORK_DIR" \
  CI=1 \
  pnpm exec vitest run \
    --reporter=junit \
    --outputFile.junit="$WORK_DIR/junit.xml" \
  >> "$LOG_DIR/vitest.log" 2>&1
echo "vitest exit code: $?" >> "$LOG_DIR/vitest.log"

# Copy the report out as root. A symlink left in its place is not followed.
if [ -f "$WORK_DIR/junit.xml" ] && [ ! -L "$WORK_DIR/junit.xml" ]; then
  cp "$WORK_DIR/junit.xml" "$LOG_DIR/junit.xml"
fi

"$PYTHON" "$TESTS_DIR/grade.py" \
  --junit "$LOG_DIR/junit.xml" \
  --tests-dir "$TESTS_DIR" \
  --out "$LOG_DIR"

exit 0
