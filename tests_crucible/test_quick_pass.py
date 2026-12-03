"""G7's quick pass: the hidden feature tests alone, in the sandbox, per mutant."""

import fnmatch
import subprocess

import pytest

from crucible import sandbox
from crucible.adapters import get_adapter
from crucible.config import load_config
from crucible.gates import mutation
from crucible.models import ScenarioResult

pytestmark = pytest.mark.docker


def test_the_quick_pass_ends_the_scenario_before_test_sh(tmp_path):
    a = get_adapter("click")
    hidden = tmp_path / a.feature_test_glob.replace("*", "probe")
    assert fnmatch.fnmatch(hidden.name, a.feature_test_glob)
    hidden.write_text("probe\n")
    hidden.chmod(0o600)  # unreadable for nobody until the quick pass's chmod
    # A full verifier slower than the quick timeout, the case the stop is for.
    (tmp_path / "test.sh").write_text("sleep 3600\n")
    quick = f"cat {a.test_dir}/{hidden.name}"
    sc = sandbox.Scenario("q", quick_cmd=quick, timeout=mutation.QUICK_TIMEOUT)
    r = sandbox.run_scenario(a, tmp_path, sc)
    assert (r.applied, r.timed_out, r.reward) == (True, False, None)
    assert r.reason == "passed the quick pass; the full verifier did not run"
    r = sandbox.run_scenario(a, tmp_path, sandbox.Scenario("k", quick_cmd="false"))
    assert (r.reward, r.reason) == (0.0, "killed by the feature tests (quick pass)")


def test_quick_pass_survivors_get_a_full_run_with_the_full_timeout(
    example_ws, monkeypatch
):
    ws, cand = example_ws
    calls = []

    def fake_run_many(adapter, tests_dir, scenarios, workers=6):
        calls.append(scenarios)
        if len(calls) == 1:  # every mutant passes the quick pass
            return [ScenarioResult(scenario=s.name) for s in scenarios]
        return [ScenarioResult(scenario=s.name, reward=0.0) for s in scenarios]

    monkeypatch.setattr(mutation, "run_many", fake_run_many)
    g = mutation.run(get_adapter("click"), ws, cand, load_config())
    quick, full = calls
    assert all(s.quick_cmd and s.timeout == mutation.QUICK_TIMEOUT for s in quick)
    assert [s.patch for s in full] == [s.patch for s in quick]
    default = sandbox.Scenario("x").timeout
    assert default > mutation.QUICK_TIMEOUT
    assert all(s.quick_cmd is None and s.timeout == default for s in full)
    assert g.metrics["killed"] == g.metrics["total"] == len(quick)


# Every mode bit pattern, plus the special bits, on files and on directories.
_MODES = [*range(0o1000), 0o4755, 0o2750, 0o1777, 0o4600, 0o7000, 0o6111]


def test_quick_pass_chmod_leaves_the_modes_chmod_r_would():
    """The quick pass skips files whose modes are already right (chmod on
    overlayfs copies a file up); the result must equal `chmod -R a+rX`."""
    line = [
        x.strip()
        for x in sandbox._SCRIPT.splitlines()
        if x.strip().startswith('find "$APP_DIR"')
    ]
    assert len(line) == 1
    script = f"""set -eu
mk() {{
  for m in {" ".join(map(str, _MODES))}; do
    printf -v o %04o "$m"
    : > "$1/f$o"; mkdir "$1/d$o"; : > "$1/d$o/f"; chmod 0600 "$1/d$o/f"
    chmod "$o" "$1/f$o" "$1/d$o"
  done
  ln -s f0600 "$1/link"
}}
mkdir /tmp/a /tmp/b; mk /tmp/a; mk /tmp/b
snap() {{ (cd "$1" && find . -printf '%m %y %p\\n' | LC_ALL=C sort); }}
snap /tmp/a > /tmp/before
chmod -R a+rX /tmp/a
APP_DIR=/tmp/b
{line[0]}
snap /tmp/a > /tmp/want; snap /tmp/b > /tmp/got
echo "entries $(wc -l < /tmp/want) changed $(diff /tmp/before /tmp/want | grep -c '^>')"
cmp /tmp/want /tmp/got && echo SAME
"""
    tag = sandbox.build_image(get_adapter("click"))
    r = subprocess.run(
        ["docker", "run", "--rm", "--network", "none", tag, "bash", "-c", script],
        capture_output=True,
        text=True,
        timeout=300,
    )
    entries, changed = (int(w) for w in r.stdout.split()[1:4:2])
    # every file and directory, the files inside the directories, the link, "."
    assert entries == 3 * len(_MODES) + 2
    assert changed > len(_MODES)  # chmod -R changed files and directories alike
    assert r.stdout.split()[-1] == "SAME", r.stdout + r.stderr
