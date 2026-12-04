"""F14: render shipped candidates into Harbor task packages, tasks/<id>/.

Layout and fields follow docs/HARBOR_TASK_SPEC.md. Every file is written
with LF endings and fixed modes and nothing carries a timestamp, so
packaging the same candidate twice gives the same `package_hash`.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from jinja2 import Template

import crucible
from crucible.config import Dirs
from crucible.models import Candidate, Certificate
from crucible.stages import calibrate
from crucible.verifier import template_path, write_lf
from crucible.workspace import Workspace

CERTIFICATE = "certificate.json"
ORG = "crucible"
AUTHOR = "Crucible task factory"
# Values from docs/HARBOR_TASK_SPEC.md.
LIMITS = {
    "verifier_timeout": 600.0,
    "agent_timeout": 1800.0,
    "build_timeout": 900.0,
    "cpus": 2,
    "memory_mb": 4096,
}


def package_hash(task_dir: Path) -> str:
    """sha256 over the sorted relative paths and bytes of every file except
    certificate.json (which records this hash)."""
    h = hashlib.sha256()
    for p in sorted(task_dir.rglob("*")):
        rel = p.relative_to(task_dir).as_posix()
        if not p.is_file() or rel == CERTIFICATE:
            continue
        h.update(rel.encode() + b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def _toml_str(s: str) -> str:
    """Escape for a TOML basic string (JSON escapes are valid TOML ones)."""
    return json.dumps(" ".join(s.split()), ensure_ascii=False)[1:-1]


def _render(adapter, name: str, **ctx) -> str:
    """templates/<name>, or the repository's own copy of it, rendered."""
    src = template_path(name, adapter.templates_dir).read_text()
    return Template(src, keep_trailing_newline=True).render(**ctx)


def _docker_ctx(adapter) -> dict:
    ctx = adapter.dockerfile_context()
    return {
        "base_image": ctx.base_image,
        "repo_url": ctx.repo_url,
        "base_commit": ctx.base_commit,
        "system_packages": ctx.system_packages,
        "install": ctx.install,
        **ctx.extra,
    }


def render_tests_dockerfile(adapter) -> str:
    """The separate verifier's image; the sandbox builds the same file
    without its final COPY (crucible.sandbox.render_verifier_dockerfile)."""
    return _render(adapter, "tests/Dockerfile.j2", **_docker_ctx(adapter))


def render_task_toml(adapter, cand: Candidate, cal: dict | None = None) -> str:
    """`cal`: the task's calibration evidence; without it the difficulty
    stays "unknown", never guessed."""
    subsystem = cand.slot.subsystem
    change_kind = cand.change_kind or cand.slot.change_kind
    return _render(
        adapter,
        "task.toml.j2",
        artifact_paths=adapter.artifact_paths,
        org=ORG,
        task_id=cand.id,
        description=_toml_str(cand.summary or cand.title),
        authors=[AUTHOR],
        keywords=[adapter.name, adapter.language, "feature", subsystem],
        author_name=AUTHOR,
        author_email="unknown",
        difficulty=cal["difficulty"] if cal else "unknown",
        category=_toml_str(cand.category or subsystem),
        tags=[adapter.name, adapter.language, "feature-development", subsystem],
        repo_url=adapter.repo_url,
        base_commit=adapter.base_commit,
        base_version=adapter.base_version,
        license=adapter.license,
        language=adapter.language,
        crucible_version=crucible.__version__,
        difficulty_source=_toml_str(calibrate.source_text(cal))
        if cal
        else "not calibrated yet: set by measured agent solve rates",
        # Not measured, so not guessed: a TOML string where a number would go.
        expert_minutes='"unknown"',
        junior_minutes='"unknown"',
        change_kind=change_kind,
        subsystem=subsystem,
        depth=cand.slot.depth,
        **LIMITS,
    )


def _repo_name(url: str) -> str:
    return "/".join(url.rstrip("/").removesuffix(".git").split("/")[-2:])


def package_one(adapter, ws: Workspace, dest: Path, cal: dict | None = None) -> Path:
    cand = ws.load()
    if not (ws.tests / "fail_to_pass.json").exists():
        raise RuntimeError(f"{cand.id}: {ws.tests} has no test lists")
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    write_lf(dest / "instruction.md", ws.instruction.read_text())
    write_lf(dest / "task.toml", render_task_toml(adapter, cand, cal))
    write_lf(
        dest / "environment" / "Dockerfile",
        _render(
            adapter,
            "environment/Dockerfile.j2",
            repo_name=_repo_name(adapter.repo_url),
            **_docker_ctx(adapter),
        ),
    )
    write_lf(
        dest / "solution" / "solve.sh",
        template_path("solution/solve.sh", adapter.templates_dir).read_text(),
        executable=True,
    )
    write_lf(dest / "solution" / "solution.patch", ws.solution.read_text())
    for p in sorted(ws.tests.iterdir()):
        if p.is_file() and p.name != "Dockerfile":
            write_lf(dest / "tests" / p.name, p.read_text(), p.suffix == ".sh")
    write_lf(dest / "tests" / "Dockerfile", render_tests_dockerfile(adapter))

    cert = Certificate(
        task_id=cand.id,
        base_commit=adapter.base_commit,
        repository=adapter.repo_url,
        package_sha256=package_hash(dest),
        slot=cand.slot,
        gates=cand.gates,
        provenance={
            "ledger_keys": cand.ledger_keys,
            "repairs": cand.repairs,
            "human_edits": [],
        },
        **calibrate.certificate_fields(cal, cand.id),
    )
    write_lf(dest / CERTIFICATE, cert.model_dump_json(indent=1) + "\n")
    return dest


def package(adapter, cfg, dirs: Dirs, ids: list[str] | None = None) -> list[Path]:
    """Package every shipped candidate under work/, or exactly `ids`."""
    if ids is None:
        ids = [
            f.parent.name
            for f in sorted(dirs.work.glob("*/candidate.json"))
            if Candidate.model_validate_json(f.read_text()).status == "shipped"
        ]
    return [
        package_one(
            adapter,
            Workspace(dirs.work / i),
            dirs.tasks / i,
            calibrate.load(dirs, i),
        )
        for i in ids
    ]


def pick_distinct(
    items: list[tuple[str, set[str]]],
) -> tuple[list[str], dict[str, tuple[str, list[str]]]]:
    """Walk `(id, top-level symbols)` in planner order; keep a task only when
    it shares no symbol with a task already kept (TASK_TAXONOMY.md rule 4).
    Returns the kept ids and {dropped id: (kept id it collides with, symbols)}."""
    kept: list[tuple[str, set[str]]] = []
    dropped: dict[str, tuple[str, list[str]]] = {}
    for tid, symbols in items:
        clash = next(((k, s & symbols) for k, s in kept if s & symbols), None)
        if clash:
            dropped[tid] = (clash[0], sorted(clash[1]))
        else:
            kept.append((tid, symbols))
    return [k for k, _ in kept], dropped


def set_gates(adapter, cfg, dirs: Dirs) -> list:
    """[G16 selection, G15 cross-task, G16 variation] over the packaged tasks.
    Two tasks that change the same top-level symbol cannot both ship: the one
    planned later is rejected at G16 and its package removed. Each gate then
    writes its evidence/set/ file, which the report turns into the
    certificates' G15 and G16 entries."""
    from crucible.gates import cross_task, variation
    from crucible.stages.forge import reject

    ids = sorted(p.parent.name for p in dirs.tasks.glob("*/task.toml"))
    by_id = {i: Workspace(dirs.work / i) for i in ids}
    cands = {i: ws.load() for i, ws in by_id.items()}
    order = sorted(ids, key=lambda i: (cands[i].slot.id, i))
    keep, dropped = pick_distinct(
        [(i, adapter.changed_symbols(by_id[i].solution.read_text())) for i in order]
    )
    for tid, (other, symbols) in dropped.items():
        reason = (
            f"changes the same top-level symbol as {other}, planned earlier: "
            f"{', '.join(symbols)}"
        )
        reject(dirs, by_id[tid], cands[tid], "G16 variation", reason, "set")
        shutil.rmtree(dirs.tasks / tid)
    workspaces = [by_id[i] for i in keep]
    return [
        cross_task.run(adapter, workspaces, dirs),
        variation.run(adapter, [cands[i] for i in keep], workspaces, cfg, dirs),
    ]
