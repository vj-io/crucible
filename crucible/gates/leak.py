"""G11 leak: the instruction must not give away the reference patch."""

from __future__ import annotations

import re
import time

from crucible.gates._scoring import added_lines, parse_patch, source_files
from crucible.models import Candidate, GateResult
from crucible.workspace import Workspace

_PRIVATE = (
    re.compile(r"^\s*(?:async\s+def|def|class)\s+(_\w+)"),
    re.compile(r"^\s*(_\w+)\s*(?::[^=]*)?=(?!=)"),
    re.compile(r"\bself\.(_\w+)\s*(?::[^=]*)?=(?!=)"),
)


def _squash(text: str) -> str:
    return " ".join(text.split())


def run(cand: Candidate, ws: Workspace, max_chars: int, adapter=None) -> GateResult:
    """`adapter` is only used to list the source files; without it it is looked
    up from the candidate id."""
    start = time.monotonic()
    if adapter is None:
        from crucible.adapters import get_adapter

        adapter = get_adapter(cand.id.split("-", 1)[0])
    instruction = ws.instruction.read_text()
    flat = _squash(instruction)
    patch = ws.solution.read_text()
    added = added_lines(patch)

    shared = sorted(
        {
            _squash(text)
            for _, _, text in added
            if len(_squash(text)) > max_chars and _squash(text) in flat
        }
    )
    paths = set(source_files(adapter)) | {f.path for f in parse_patch(patch)}
    named = sorted(
        p
        for p in paths
        if p in instruction
        or re.search(
            rf"(?<![\w/.-]){re.escape(p.rsplit('/', 1)[-1])}(?!\w)", instruction
        )
    )
    private = sorted(
        {
            m.group(1)
            for _, _, text in added
            for rx in _PRIVATE
            if (m := rx.search(text)) and not m.group(1).endswith("__")
            if re.search(rf"\b{re.escape(m.group(1))}\b", instruction)
        }
    )
    details = ws.write_gate_details(
        "leak",
        {"shared_lines": shared, "source_paths_named": named, "private_names": private},
    )
    return GateResult(
        gate="G11 leak",
        group="specified",
        priority="must",
        passed=not (shared or named or private),
        metrics={
            "shared_lines": len(shared),
            "source_paths_named": len(named),
            "private_names": len(private),
            "max_chars": max_chars,
        },
        details_path=details,
        seconds=round(time.monotonic() - start, 2),
    )
