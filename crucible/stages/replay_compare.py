"""Compare two task trees by package hash (`make replay`)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

CERTIFICATE = "certificate.json"


def local_package_hash(task_dir: Path) -> str:
    """sha256 over sorted relative paths and file bytes, certificate excluded.

    The certificate is excluded because it records the hash itself and the
    wall-clock facts of a run; everything else in a package must replay
    byte for byte.
    """
    h = hashlib.sha256()
    for p in sorted(task_dir.rglob("*")):
        if not p.is_file() or p.relative_to(task_dir).as_posix() == CERTIFICATE:
            continue
        rel = p.relative_to(task_dir).as_posix()
        h.update(rel.encode() + b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def package_hash(task_dir: Path) -> str:
    """The infra worker's rule when it exists, the identical local rule
    until then. Both sides of a comparison always use the same function."""
    try:
        from crucible.stages.package import package_hash as shared
    except ImportError:
        return local_package_hash(task_dir)
    return shared(task_dir)


def task_hashes(tasks_dir: Path) -> dict[str, str]:
    if not tasks_dir.is_dir():
        return {}
    return {
        d.name: package_hash(d)
        for d in sorted(tasks_dir.iterdir())
        if d.is_dir() and (d / "task.toml").exists()
    }


def replay_compare(a: Path, b: Path, evidence_dir: Path | None = None) -> int:
    """Print a table of package hashes for two `tasks/` trees and write
    `evidence/replay.json`. Returns 0 only when both trees hold the same
    task ids with equal hashes (and at least one task)."""
    a, b = Path(a), Path(b)
    ha, hb = task_hashes(a), task_hashes(b)
    ids = sorted(set(ha) | set(hb))
    rows = []
    for tid in ids:
        x, y = ha.get(tid), hb.get(tid)
        status = "match" if x and x == y else "differ" if x and y else "missing"
        rows.append({"task": tid, "a": x, "b": y, "status": status})
    ok = bool(rows) and all(r["status"] == "match" for r in rows)

    width = max([len(r["task"]) for r in rows] + [4])
    print(f"{'task':<{width}}  {'a':<12}  {'b':<12}  status")
    for r in rows:
        print(
            f"{r['task']:<{width}}  {(r['a'] or '-')[:12]:<12}  "
            f"{(r['b'] or '-')[:12]:<12}  {r['status']}"
        )
    print("replay: identical" if ok else "replay: NOT identical")

    out = evidence_dir if evidence_dir is not None else a.parent / "evidence"
    out.mkdir(parents=True, exist_ok=True)
    (out / "replay.json").write_text(
        json.dumps(
            {
                "a": str(a),
                "b": str(b),
                "identical": ok,
                "tasks": rows,
                "rule": "sha256 over sorted relative paths and bytes, certificate.json excluded",
            },
            indent=1,
        )
        + "\n"
    )
    return 0 if ok else 1
