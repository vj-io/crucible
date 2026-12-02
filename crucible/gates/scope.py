"""G14 scope: the reference stays in the package source, adds no third-party
dependency, and neither it nor the tests touch the network, processes or
secrets."""

from __future__ import annotations

import re
import sys
import time
from typing import get_args

from crucible.config import Config
from crucible.gates._scoring import added_lines, parse_patch, under
from crucible.models import Candidate, ChangeKind, GateResult
from crucible.workspace import Workspace

_IMPORT = re.compile(r"^\s*(?:from\s+(\S+)\s+import\b|import\s+(.+))")
_FORBIDDEN = re.compile(
    r"\b(socket|subprocess|urllib|httpx|requests|http\.client|ftplib|smtplib|telnetlib|pty|Popen)\b"
    r"|\bos\.(system|popen|exec\w*|spawn\w*)\b"
    r"|(api|secret|auth|access)[_-]?(key|token)|\b(password|passwd|credentials?)\b|\bAWS_\w+",
    re.I,
)


def _imported_roots(text: str) -> list[str]:
    m = _IMPORT.match(text)
    if not m:
        return []
    if m.group(1):
        return [] if m.group(1).startswith(".") else [m.group(1).split(".")[0]]
    return [
        part.split(" as ")[0].strip().split(".")[0] for part in m.group(2).split(",")
    ]


def run(adapter, cand: Candidate, ws: Workspace, cfg: Config) -> GateResult:
    start = time.monotonic()
    patch = ws.solution.read_text() if ws.solution.exists() else ""
    files = parse_patch(patch)
    added = added_lines(patch)
    allowed = set(sys.stdlib_module_names) | {adapter.package_import}
    problems: list[dict] = []

    if not files:
        problems.append(
            {"check": "patch", "detail": "empty or missing reference patch"}
        )
    for f in files:
        if not under(f.path, adapter.source_pathspecs()):
            problems.append({"check": "outside-source", "detail": f.path})
    for path, no, text in added:
        for root in _imported_roots(text):
            if root not in allowed:
                problems.append(
                    {
                        "check": "third-party-import",
                        "detail": f"{path}:{no} {text.strip()}",
                    }
                )
        if m := _FORBIDDEN.search(text):
            problems.append(
                {"check": "forbidden", "detail": f"{path}:{no} {m.group(0)}"}
            )
    for name, body in ws.feature_tests().items():
        for no, text in enumerate(body.splitlines(), 1):
            if m := _FORBIDDEN.search(text):
                problems.append(
                    {
                        "check": "forbidden-in-tests",
                        "detail": f"{name}:{no} {m.group(0)}",
                    }
                )
    if cand.change_kind not in get_args(ChangeKind):
        problems.append({"check": "change-kind", "detail": str(cand.change_kind)})

    size = len(added)
    lim = cfg.gates.patch_size
    warning = (
        "below min_added_lines"
        if size < lim["min_added_lines"]
        else "above max_added_lines"
        if size > lim["max_added_lines"]
        else None
    )
    if warning:
        problems.append({"check": "patch-size", "detail": f"{size} lines, {warning}"})
    details = ws.write_gate_details(
        "scope",
        {"problems": problems, "files": [f.path for f in files], "added_lines": size},
    )
    return GateResult(
        gate="G14 scope",
        group="distinct",
        priority="must",
        passed=not problems,
        metrics={
            "problems": len(problems),
            "files": len(files),
            "added_lines": size,
            "patch_size_warning": warning,
            "change_kind": cand.change_kind,
        },
        details_path=details,
        seconds=round(time.monotonic() - start, 2),
    )
