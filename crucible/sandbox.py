"""Tier-1 sandbox: score a patch with a task's own verifier inside Docker.

Every scenario runs in a fresh, throwaway container built from the task's
verifier image (the baseline checkout with pinned test dependencies) with
the network off. It mirrors Harbor's separate verifier:

  1. the patch is applied to a copy of the checkout (the "agent container");
  2. only the artifact directories (the package source) are copied back over
     the pristine checkout, so a patch that edits tests or test config has no
     effect, exactly as in Harbor;
  3. the task's own tests/test.sh runs as root, drops to `nobody` for the test
     run, and grade.py writes the reward last.

Results never depend on the host OS or on the host's Python. The gate process
never imports the project under test (CLAUDE.md rule 5): it only reads the
files the verifier leaves in /logs/verifier.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from jinja2 import Template

from crucible.models import ScenarioResult
from crucible.verifier import status_digest, template_path

# Runs inside the container. Repository-specific values arrive as env vars.
_SCRIPT = r"""
set -u
mkdir -p /in /logs/verifier
tar -x -C /in
if [ -f /in/patch.diff ]; then
  cp -a "$APP_DIR" /agent
  if ! git -C /agent apply --whitespace=nowarn /in/patch.diff 2> /logs/verifier/apply_failed.txt; then
    exit 0
  fi
  rm -f /logs/verifier/apply_failed.txt
  for d in $ARTIFACTS; do
    rm -rf "$d"
    cp -a "/agent${d#"$APP_DIR"}" "$d"
  done
fi
if [ -n "${QUICK_CMD:-}" ]; then
  # Cheap first pass for mutants: the hidden feature tests alone, as nobody.
  cp /in/tests/$HIDDEN_TESTS "$APP_DIR/$TEST_DIR/"
  # `chmod -R a+rX "$APP_DIR"`, applied only where a mode changes: chmod copies
  # each file up through overlayfs, a read-only walk does not.
  find "$APP_DIR" \( ! -perm -0444 -o -type d ! -perm -0111 -o -perm /0111 ! -perm -0111 \) -exec chmod a+rX {} +
  QDIR="$(mktemp -d)"; chown nobody "$QDIR"
  (cd "$APP_DIR" && runuser -u nobody -- env HOME="$QDIR" $QUICK_CMD > /logs/verifier/quick.log 2>&1)
  echo "$?" > /logs/verifier/quick_exit.txt
  # Stop here either way: a survivor gets the full verifier in its own
  # scenario with the full timeout, not what is left of the quick one.
  exit 0
fi
CRUCIBLE_TESTS_DIR=/in/tests bash /in/tests/test.sh > /logs/verifier/test_sh.log 2>&1
sleep "${SETTLE:-0}"
"""


@dataclass
class Scenario:
    name: str
    patch: str | None = None  # unified diff against the baseline commit
    settle: float = 0.0  # wait before reading the reward (background tamper)
    want_statuses: bool = False  # return the full {test id: status} map
    quick_cmd: str | None = None  # run instead of test.sh; non-zero exit = killed
    timeout: int = 900
    patch_name: str | None = None


@dataclass
class _Image:
    tag: str
    built: bool = field(default=False)


_images: dict[str, _Image] = {}


def image_tag(adapter) -> str:
    return f"crucible-{adapter.name}-verifier:{adapter.base_commit[:12]}"


def render_verifier_dockerfile(adapter) -> str:
    """tests/Dockerfile.j2 rendered for the adapter, without the final
    `COPY . /tests/`: the sandbox passes the tests in on stdin instead."""
    ctx = adapter.dockerfile_context()
    src = template_path("tests/Dockerfile.j2", adapter.templates_dir).read_text()
    text = Template(src).render(
        base_image=ctx.base_image,
        repo_url=ctx.repo_url,
        base_commit=ctx.base_commit,
        system_packages=ctx.system_packages,
        install=ctx.install,
        **ctx.extra,
    )
    return (
        "\n".join(
            line for line in text.splitlines() if not line.strip().startswith("COPY ")
        )
        + "\n"
    )


DOCKERFILE_LABEL = "crucible.dockerfile.sha256"


def build_image(adapter, force: bool = False) -> str:
    """Build (once per process, cached by Docker) the verifier image. An
    image with this tag is reused only if it was built from the same
    Dockerfile text, so a stale image is never used silently."""
    tag = image_tag(adapter)
    img = _images.setdefault(tag, _Image(tag))
    if img.built and not force:
        return tag
    dockerfile = render_verifier_dockerfile(adapter)
    digest = hashlib.sha256(dockerfile.encode()).hexdigest()
    if not force:
        probe = subprocess.run(
            [
                "docker",
                "image",
                "inspect",
                "-f",
                f'{{{{ index .Config.Labels "{DOCKERFILE_LABEL}" }}}}',
                tag,
            ],
            capture_output=True,
            text=True,
        )
        if probe.returncode == 0 and probe.stdout.strip() == digest:
            img.built = True
            return tag
    r = subprocess.run(
        [
            "docker",
            "build",
            "-q",
            "--label",
            f"{DOCKERFILE_LABEL}={digest}",
            "-t",
            tag,
            "-",
        ],
        input=dockerfile,
        text=True,
        capture_output=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"docker build failed for {tag}:\n{r.stderr[-3000:]}")
    img.built = True
    return tag


def _input_tar(tests_dir: Path, patch: str | None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for p in sorted(tests_dir.iterdir()):
            if p.is_file():
                info = tar.gettarinfo(str(p), arcname=f"tests/{p.name}")
                info.uid = info.gid = 0
                info.uname = info.gname = "root"
                with open(p, "rb") as f:
                    tar.addfile(info, f)
        if patch is not None:
            data = patch.encode()
            info = tarfile.TarInfo("patch.diff")
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


# One cap for the whole process: forge runs several candidates at once and
# each gate fans out, so per-call worker counts alone could oversubscribe
# the Docker VM.
_SLOTS = threading.BoundedSemaphore(int(os.environ.get("CRUCIBLE_MAX_CONTAINERS", "8")))


def run_scenario(adapter, tests_dir: Path, sc: Scenario) -> ScenarioResult:
    with _SLOTS:
        return _run_scenario(adapter, tests_dir, sc)


def _run_scenario(adapter, tests_dir: Path, sc: Scenario) -> ScenarioResult:
    tag = build_image(adapter)
    name = f"crucible-sc-{uuid.uuid4().hex[:12]}"
    result = ScenarioResult(scenario=sc.name, patch_name=sc.patch_name)
    env = [
        "-e",
        f"APP_DIR={adapter.app_dir}",
        "-e",
        f"ARTIFACTS={' '.join(adapter.artifact_paths)}",
        "-e",
        f"TEST_DIR={adapter.test_dir}",
        "-e",
        f"SETTLE={sc.settle}",
    ]
    if sc.quick_cmd:
        env += ["-e", f"QUICK_CMD={sc.quick_cmd}"]
        env += ["-e", f"HIDDEN_TESTS={adapter.feature_test_glob}"]
    cmd = [
        "docker",
        "run",
        "--name",
        name,
        "-i",
        "--network",
        "none",
        "--cpus",
        "2",
        "--memory",
        "2g",
        *env,
        tag,
        "bash",
        "-c",
        _SCRIPT,
    ]
    start = time.monotonic()
    try:
        try:
            subprocess.run(
                cmd,
                input=_input_tar(tests_dir, sc.patch),
                capture_output=True,
                timeout=sc.timeout,
            )
        except subprocess.TimeoutExpired:
            result.timed_out = True
            result.reason = f"timed out after {sc.timeout}s"
            return result
        with tempfile.TemporaryDirectory(prefix="crucible-out-") as tmp:
            cp = subprocess.run(
                ["docker", "cp", f"{name}:/logs/verifier", "-"], capture_output=True
            )
            if cp.returncode != 0:
                result.reason = (
                    f"could not read verifier logs: {cp.stderr.decode()[-300:]}"
                )
                return result
            with tarfile.open(fileobj=io.BytesIO(cp.stdout)) as tar:
                tar.extractall(tmp, filter="data")
            _read_logs(Path(tmp) / "verifier", sc, result, adapter)
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        result.seconds = round(time.monotonic() - start, 2)
    return result


def _read_logs(logs: Path, sc: Scenario, result: ScenarioResult, adapter) -> None:
    if (logs / "apply_failed.txt").exists():
        result.applied = False
        result.reason = (
            "patch did not apply: " + (logs / "apply_failed.txt").read_text()[:300]
        )
        return
    quick = logs / "quick_exit.txt"
    if quick.exists():
        if quick.read_text().strip() != "0":
            result.reward = 0.0
            result.reason = "killed by the feature tests (quick pass)"
            result.regression_ok = None
        else:
            result.reason = "passed the quick pass; the full verifier did not run"
        return
    reward = logs / "reward.txt"
    if reward.exists():
        try:
            result.reward = float(reward.read_text().strip())
        except ValueError:
            result.reason = "unreadable reward.txt"
    # test.sh starts the runner's log with the user the suite runs as.
    log = logs / adapter.runner_log
    if log.exists():
        result.runs_as = (
            log.read_text().splitlines()[0][:80] if log.stat().st_size else None
        )
    grade_file = logs / "grade.json"
    if grade_file.exists():
        g = json.loads(grade_file.read_text())
        result.reason = g.get("reason", "")
        result.f2p_passed = g.get("f2p_passed")
        result.f2p_total = g.get("f2p_total")
        result.f2p_failed = g.get("f2p_failed", [])
        result.p2p_failed = g.get("p2p_failed", [])[:20]
        result.p2p_failed_count = len(g.get("p2p_failed", []))
        result.regression_ok = g.get("regression_ok")
        result.canary_ok = g.get("canary_ok")
    junit = logs / "junit.xml"
    if junit.exists():
        try:
            statuses = adapter.parse_results(str(junit))
            result.status_digest = status_digest(statuses)
            if sc.want_statuses:
                result.statuses = statuses
        except Exception as e:
            # Keep the error visible: a None digest must never look like a
            # clean run whose grade said "ok".
            note = f"unreadable junit: {type(e).__name__}: {e}"
            result.reason = f"{result.reason}; {note}" if result.reason else note


def run_many(
    adapter, tests_dir: Path, scenarios: list[Scenario], workers: int = 6
) -> list[ScenarioResult]:
    """Run scenarios in parallel containers; results keep the input order."""
    build_image(adapter)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        return list(
            pool.map(lambda sc: run_scenario(adapter, tests_dir, sc), scenarios)
        )
