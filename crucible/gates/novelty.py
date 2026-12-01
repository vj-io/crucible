"""G13 novelty: the candidate's new names must not exist, at the baseline or
at upstream HEAD, in the source or the docs."""

from __future__ import annotations

import difflib
import re
import time

from crucible.gates._scoring import defined_names, ere, git_grep
from crucible.models import Candidate, GateResult
from crucible.workspace import Workspace

MAX_HITS = 5
NEAREST = 5


def nearest_existing(adapter, names: list[str], ref: str = "HEAD") -> list[str]:
    """The public names already in the source that look most like the candidate's."""
    existing = sorted(n for n in defined_names(adapter, ref) if not n.startswith("_"))
    scored: dict[str, float] = {}
    for raw in names:
        bare = re.sub(r"^[-\s]+|[=(].*$", "", raw).split(".")[-1].lower()
        for n in existing:
            ratio = difflib.SequenceMatcher(None, bare, n.lower()).ratio()
            scored[n] = max(scored.get(n, 0.0), ratio)
    return sorted(scored, key=lambda n: (-scored[n], n))[:NEAREST]


def run(adapter, cand: Candidate, ws: Workspace) -> GateResult:
    start = time.monotonic()
    # Only the names and flags the candidate introduces are searched.
    # changed_symbols also lists existing names the feature modifies (a class
    # that gains a parameter), which exist by definition; they only feed the
    # nearest-existing list the judge reads.
    probes = adapter.novelty_probes(list(dict.fromkeys(cand.novelty_probes)))
    names = list(dict.fromkeys([*cand.novelty_probes, *cand.changed_symbols]))
    refs = {"baseline": adapter.base_commit, "upstream_head": "HEAD"}
    pathspecs = adapter.novelty_pathspecs()
    rows, found, error = [], 0, ""
    try:
        for probe in probes:
            row = {"probe": probe}
            for label, ref in refs.items():
                hits = git_grep(adapter, ref, ere(probe), pathspecs)
                row[label] = {"count": len(hits), "first": hits[:MAX_HITS]}
                found += len(hits)
            rows.append(row)
        nearest = nearest_existing(adapter, names)
    except RuntimeError as e:
        # a malformed probe fails this gate; it must not crash the pipeline
        nearest, error = [], str(e)
    reason = error or ("no probes to search" if not probes else "")
    details = ws.write_gate_details(
        "novelty",
        {"probes": rows, "nearest_existing": nearest, "refs": refs, "error": reason},
    )
    return GateResult(
        gate="G13 novelty",
        group="distinct",
        priority="must",
        passed=not reason and found == 0,
        metrics={
            "probes": len(probes),
            "hits": found,
            "nearest_existing": ", ".join(nearest),
            "reason": reason or None,
        },
        details_path=details,
        seconds=round(time.monotonic() - start, 2),
    )
