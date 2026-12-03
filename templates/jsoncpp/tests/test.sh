#!/bin/bash
# Harbor verifier entry point for Crucible jsoncpp tasks.
#
# Runs in the verifier container after the agent has finished. That
# container is built from tests/Dockerfile (pristine jsoncpp checkout,
# configured and built in /app/build), and Harbor re-materialises the
# agent's artifact dirs (/app/src/lib_json, /app/include/json) on top.
#
# Defence in depth, because the code under test is untrusted:
#   1. reward.txt starts at 0.0 and only grade.py raises it (fail closed)
#   2. every path that is not agent-editable source is put back to the
#      pristine commit (src/lib_json/CMakeLists.txt is build configuration
#      inside an artifact dir) and untracked files there are removed; the
#      hidden feature tests and the canary are then compiled into the
#      jsoncpp_test binary by this script, not by any file the agent wrote
#   3. the build and every test run as the unprivileged user "nobody"
#      (runuser -u nobody, empty environment), so code under test cannot
#      write the reward or the report; the tests dir (lists, canary) is
#      closed to "nobody" before anything runs as it, the build included
#   4. each unit test runs in its own process; every process "nobody" left
#      behind is killed after each test and before the report is written
#   5. the JUnit report is written by root from exit codes and the runner's
#      own "Testing <name>: OK" line; a test with no such line (crash,
#      timeout, failed build) counts as failed
#   6. grade.py runs as root and never loads the library; no network and no
#      installs at verify time
#
# With CRUCIBLE_AGENT_SRC set (the host helper ./crucible-test, never set by
# Harbor or the sandbox) the agent-editable source and test files are taken
# from that checkout, the arguments select tests, and nothing is graded.

set -u

LOG_DIR="${CRUCIBLE_LOG_DIR:-/logs/verifier}"
TESTS_DIR="${CRUCIBLE_TESTS_DIR:-/tests}"
APP_DIR="${CRUCIBLE_APP_DIR:-/app}"
PYTHON="${CRUCIBLE_PYTHON:-python3}"
AGENT_SRC="${CRUCIBLE_AGENT_SRC:-}"

mkdir -p "$LOG_DIR"
echo "0.0" > "$LOG_DIR/reward.txt"

cd "$APP_DIR" || { echo "missing $APP_DIR" > "$LOG_DIR/verifier_error.txt"; exit 0; }

if [ -n "$AGENT_SRC" ]; then
  TESTS_DIR="$(mktemp -d)"
fi
WORK_DIR="$(mktemp -d)"
RUN_AS=""

if [ "$(id -u)" = "0" ] && command -v runuser > /dev/null && id nobody > /dev/null 2>&1; then
  chmod go-w "$LOG_DIR" "$LOG_DIR/reward.txt"
  # The lists would tell code under test which tests to fake and which one
  # is the canary; closed before the build, since a header can #include a file.
  chmod 700 "$TESTS_DIR"
  chown nobody "$WORK_DIR"
  RUN_AS="nobody"
  echo "jsoncpp tests run as: nobody" > "$LOG_DIR/tests.log"
else
  echo "jsoncpp tests run as: $(id -un) (no privilege drop available)" > "$LOG_DIR/tests.log"
fi

"$PYTHON" -I - "$APP_DIR" "$TESTS_DIR" "$WORK_DIR" "$LOG_DIR" "$RUN_AS" "$@" \
  >> "$LOG_DIR/tests.log" 2>&1 <<'HARNESS'
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

EDITABLE = ("src/lib_json", "include/json")  # what an agent may change
PINNED = ("src/lib_json/CMakeLists.txt",)  # build configuration inside them
TEST_DIR = "src/test_lib_json"
MAIN = "main.cpp"
HIDDEN = re.compile(r"test_[a-z0-9_]+_feature\.cpp")  # adapter.feature_test_glob
BINARY = "build/bin/jsoncpp_test"
CTEST_CLASS = "ctest"
CTEST_ROWS = ("jsoncpp_readerwriter", "jsoncpp_readerwriter_json_checker")
BUILD_TIMEOUT = 480
TEST_TIMEOUT = 20
TEST_BUDGET = 300  # seconds for every test run together; the rest fail

# A C++ source with comments, string and character literals and macro
# definitions blanked, so only real JSONTEST_FIXTURE_LOCAL uses remain.
CODE = re.compile(
    r'R"(?P<d>[^()\\\s]{0,16})\(.*?\)(?P=d)"'
    r'|"(?:\\.|[^"\\\n])*"'
    r"|'(?:\\.|[^'\\\n])*'"
    r"|//[^\n]*"
    r"|/\*.*?\*/"
    r"|^[ \t]*#[ \t]*define\b(?:\\\n|[^\n])*",
    re.S | re.M,
)
FIXTURE = re.compile(r"\bJSONTEST_FIXTURE_LOCAL\s*\(\s*(\w+)\s*,\s*(\w+)\s*\)")
XML_BAD = re.compile("[^\t\n\r\x20-퟿-�\U00010000-\U0010ffff]")


def tests_in(source):
    """Test names ("Fixture/name") a source file defines."""
    return [f"{a}/{b}" for a, b in FIXTURE.findall(CODE.sub(" ", source))]


def verdict(name, rc, out):
    """Passed only when the process exited 0 and the runner's last word for
    this test was OK, with no FAILED status (whose details follow it) after
    its "Testing <name>: " line. Fail closed: a test's own output must not
    contain a FAILED line."""
    marker = f"Testing {name}: "
    i = out.rfind(marker)
    rest = out[i + len(marker) :]
    return rc == 0 and i >= 0 and rest.endswith("OK\n") and "FAILED\n" not in rest


def junit(rows):
    """rows: (classname, name, passed, message, seconds)."""
    suite = ET.Element(
        "testsuite",
        name="jsoncpp",
        tests=str(len(rows)),
        failures=str(sum(not r[2] for r in rows)),
    )
    for cls, name, passed, message, seconds in rows:
        case = ET.SubElement(
            suite, "testcase", classname=cls, name=name, time=f"{seconds:.3f}"
        )
        if not passed:
            text = XML_BAD.sub("?", message or "failed")
            failure = ET.SubElement(case, "failure", message=text.splitlines()[0][:200])
            failure.text = text
    root = ET.Element("testsuites")
    root.append(suite)
    return ET.tostring(root, encoding="unicode")


def main(argv):
    app, tests_dir, work, log_dir, run_as = argv[:5]
    args = argv[5:]
    agent = os.environ.get("CRUCIBLE_AGENT_SRC", "")
    junit_out = os.environ.get("CRUCIBLE_JUNIT_OUT", "")
    started = time.monotonic()

    def say(text):
        print(text, flush=True)

    def run_as_user(cmd, timeout):
        """(exit code or None on timeout, stdout, stderr, leftovers killed).
        Output goes to files, not pipes, so a process left behind cannot hold
        the run open; leftovers are killed before the files are read."""
        env = ["env", "-i", f"HOME={work}", "PATH=/usr/local/bin:/usr/bin:/bin", "LANG=C.UTF-8"]
        full = (["runuser", "-u", run_as, "--"] if run_as else []) + env + cmd
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            p = subprocess.Popen(
                full, cwd=app, stdout=out, stderr=err, stdin=subprocess.DEVNULL
            )
            try:
                rc = p.wait(timeout)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
                rc = None
            left = kill_leftovers()
            texts = []
            for f in (out, err):
                size = f.seek(0, os.SEEK_END)
                f.seek(max(0, size - 65536))
                texts.append(f.read().decode(errors="replace"))
        return rc, texts[0], texts[1], left

    def processes_of(user):
        """{pid: command line} of the user's running processes, from /proc."""
        import pwd

        uid = str(pwd.getpwnam(user).pw_uid)
        found = {}
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                with open(f"/proc/{pid}/status") as f:
                    if any(ln.split()[1] == uid for ln in f if ln.startswith("Uid:")):
                        with open(f"/proc/{pid}/cmdline", "rb") as c:
                            found[pid] = c.read().replace(b"\0", b" ").decode(errors="replace")[:120]
            except OSError:
                pass
        return found

    def kill_leftovers():
        """The command lines of the test user's processes that were still
        running, all killed."""
        if not run_as:
            return []
        left = processes_of(run_as)
        if left:
            subprocess.run(
                ["runuser", "-u", run_as, "--", "bash", "-c", "kill -9 -1 2> /dev/null"],
                capture_output=True,
            )
        return [f"{pid} {cmd}" for pid, cmd in sorted(left.items())]

    def git(*a):
        return subprocess.run(["git", "-C", app, *a], capture_output=True)

    def editable(path):
        return path not in PINNED and any(
            path == d or path.startswith(d + "/") for d in EDITABLE
        )

    # --- agent mode: take the source and the test files from the checkout --
    selected_files, selected_names = set(), set()
    if agent:
        for d in EDITABLE:
            shutil.rmtree(os.path.join(app, d), ignore_errors=True)
            if os.path.isdir(os.path.join(agent, d)):
                shutil.copytree(
                    os.path.join(agent, d), os.path.join(app, d),
                    ignore_dangling_symlinks=True,
                )
        for name in os.listdir(os.path.join(agent, TEST_DIR)):
            if HIDDEN.fullmatch(name):
                shutil.copyfile(
                    os.path.join(agent, TEST_DIR, name), os.path.join(tests_dir, name)
                )
        for a in args:
            if a.startswith("-"):
                say(f"note: option {a} ignored")
            elif a.endswith(".cpp"):
                base = os.path.basename(a)
                if base != MAIN and not HIDDEN.fullmatch(base):
                    say(f"error: {a}: name {TEST_DIR}/{MAIN} or a {TEST_DIR}/test_<slug>_feature.cpp file")
                    return 2
                if base != MAIN and not os.path.isfile(os.path.join(tests_dir, base)):
                    say(f"error: {a}: no such file in {TEST_DIR}/")
                    return 2
                selected_files.add(base[: -len(".cpp")])
            elif "::" in a:
                stem, _, name = a.partition("::")
                selected_names.add(
                    (os.path.basename(stem).removesuffix(".cpp"), name)
                )
            elif "/" in a or a in CTEST_ROWS:
                selected_names.add((None, a))
            else:
                say(f"error: {a}: give test files, Fixture/name or file::Fixture/name")
                return 2

    def selected(cls, name):
        if not (selected_files or selected_names):
            return True
        return (
            cls in selected_files
            or (cls, name) in selected_names
            or (None, name) in selected_names
        )

    # --- pristine everything that is not agent-editable source -------------
    status = git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames")
    changed, restored, removed = [], [], []
    entries = [e for e in status.stdout.decode(errors="surrogateescape").split("\0") if e]
    for e in sorted(entries, key=lambda e: e[:2] != "??"):
        code, path = e[:2], e[3:]
        full = os.path.join(app, path)
        if editable(path):
            if os.path.lexists(full):
                changed.append(path)
        elif code == "??":
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.unlink(full)
            removed.append(path)
        else:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            git("checkout", "-q", "HEAD", "--", path)
            restored.append(path)
    if status.returncode != 0:
        say(f"error: git status failed: {status.stderr.decode(errors='replace')}")
    for path in restored:
        say(f"restored to the pristine commit: {path}")
    for path in removed:
        say(f"removed untracked file: {path}")
    # Harbor keeps the agent's file times; a changed file must rebuild even
    # when its time is older than the image's build.
    now = time.time()
    for path in changed:
        try:
            os.utime(os.path.join(app, path), (now, now))
        except OSError:
            pass
    if changed:
        say(f"changed source ({len(changed)}): {' '.join(changed)}")

    # --- hidden feature tests and the canary -------------------------------
    hidden = sorted(n for n in os.listdir(tests_dir) if HIDDEN.fullmatch(n))
    sources = {"main": open(os.path.join(app, TEST_DIR, MAIN), encoding="utf-8").read()}
    if hidden:
        lines = [
            "",
            "// Hidden feature tests: compiled in this translation unit so that",
            "// JSONTEST_FIXTURE_LOCAL registers them with this file's runner.",
        ]
        for name in hidden:
            shutil.copyfile(
                os.path.join(tests_dir, name), os.path.join(app, TEST_DIR, name)
            )
            with open(os.path.join(tests_dir, name), encoding="utf-8", errors="replace") as f:
                sources[name[: -len(".cpp")]] = f.read()
            lines.append(f'#include "{name}"')
        with open(os.path.join(app, TEST_DIR, MAIN), "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    say(f"hidden test files ({len(hidden)}): {' '.join(hidden)}")
    cases = [(cls, name) for cls, src in sources.items() for name in tests_in(src)]

    if run_as:
        subprocess.run(["chown", "-R", run_as, "build", "test/data"], cwd=app)
        subprocess.run(["chmod", "-R", "a+rX", app])

    # --- build -------------------------------------------------------------
    def build():
        t0 = time.monotonic()
        rc, out, err, left = run_as_user(["cmake", "--build", "build", "-j", "2"], BUILD_TIMEOUT)
        for proc in left:
            say(f"killed a process left behind by the build: {proc}")
        say(f"build exit code: {rc} ({time.monotonic() - t0:.1f}s)")
        if rc != 0:
            say("\n".join((out + err).splitlines()[-150:]))
        return rc

    rc = build()
    built = rc == 0
    dropped = False
    if not built and hidden and rc is not None:
        # One binary holds every test, so a hidden test that calls a name this
        # source lacks (a new API, at the baseline) would fail the upstream
        # tests too. Rebuild without the hidden files: the upstream tests run,
        # and every hidden test fails as not compiled.
        say("rebuilding without the hidden test files")
        git("checkout", "-q", "HEAD", "--", f"{TEST_DIR}/{MAIN}")
        dropped = True
        built = build() == 0

    # --- run ---------------------------------------------------------------
    rows = []
    listed = set()
    if built:
        rc, out, err, left = run_as_user([BINARY, "--list-tests"], 60)
        listed = set(out.splitlines()) if rc == 0 else set()
        for proc in left:
            say(f"killed a process left behind by --list-tests: {proc}")
        if rc != 0:
            say(f"jsoncpp_test --list-tests failed with exit code {rc}: {err[-500:]}")
    unbuilt = []
    deadline = time.monotonic() + TEST_BUDGET
    for cls, name in cases:
        if not selected(cls, name):
            continue
        if not built:
            rows.append((cls, name, False, "not run: the build failed", 0.0))
            continue
        if dropped and cls != "main":
            rows.append((cls, name, False, "not run: the hidden test files do not compile against this source", 0.0))
            continue
        if name not in listed:
            if cls == "main":
                unbuilt.append(name)  # behind a preprocessor condition here
            else:
                rows.append((cls, name, False, "not registered in jsoncpp_test", 0.0))
            continue
        if time.monotonic() > deadline:
            rows.append((cls, name, False, f"not run: the {TEST_BUDGET}s test budget was used up", 0.0))
            continue
        t0 = time.monotonic()
        rc, out, err, left = run_as_user([BINARY, "--test", name], TEST_TIMEOUT)
        seconds = time.monotonic() - t0
        passed = verdict(name, rc, out)
        detail = "" if passed else (
            f"exit code {rc}" + (" (timed out)" if rc is None else "")
            + f"\n--- stdout\n{out[-3000:]}"
        )
        if err.strip():
            detail += f"\n--- stderr\n{err[-1500:]}"
        rows.append((cls, name, passed, detail, seconds))
        say(f"{'PASS' if passed else 'FAIL'} {cls}::{name}" + (f"\n{detail}" if detail else ""))
        for proc in left:
            say(f"killed a process left behind by {cls}::{name}: {proc}")
    if unbuilt:
        say(f"not compiled in this configuration ({len(unbuilt)}): {' '.join(unbuilt)}")
    for name in CTEST_ROWS:
        if not selected(CTEST_CLASS, name):
            continue
        if not built:
            rows.append((CTEST_CLASS, name, False, "not run: the build failed", 0.0))
            continue
        t0 = time.monotonic()
        rc, out, err, left = run_as_user(
            ["ctest", "--test-dir", "build", "-R", f"^{name}$", "--no-tests=error",
             "--output-on-failure", "--timeout", "120"],
            180,
        )
        passed = rc == 0
        detail = "" if passed else f"exit code {rc}\n{(out + err)[-3000:]}"
        rows.append((CTEST_CLASS, name, passed, detail, time.monotonic() - t0))
        say(f"{'PASS' if passed else 'FAIL'} {CTEST_CLASS}::{name}" + (f"\n{detail}" if detail else ""))
        for proc in left:
            say(f"killed a process left behind by {CTEST_CLASS}::{name}: {proc}")
    for _ in range(3):
        for proc in kill_leftovers():
            say(f"killed a process left behind after the last test: {proc}")

    # --- report, written by root ---------------------------------------------
    report = junit(rows)
    path = os.path.join(log_dir, "junit.xml")
    if os.path.lexists(path):
        os.unlink(path)
    with open(path, "w", encoding="utf-8") as f:
        f.write(report)
    if junit_out:
        with open(junit_out, "w", encoding="utf-8") as f:
            f.write(report)
    failed = sum(not r[2] for r in rows)
    say(
        f"{len(rows) - failed} passed, {failed} failed, build {'ok' if built else 'FAILED'}"
        f"{', hidden tests not compiled' if dropped else ''}"
        f" ({time.monotonic() - started:.1f}s)"
    )
    return 0 if built and not failed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
HARNESS
status=$?

if [ -n "$AGENT_SRC" ]; then
  cat "$LOG_DIR/tests.log"
  exit "$status"
fi

"$PYTHON" "$TESTS_DIR/grade.py" \
  --junit "$LOG_DIR/junit.xml" \
  --tests-dir "$TESTS_DIR" \
  --out "$LOG_DIR"

exit 0
