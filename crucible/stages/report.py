"""F16: evidence, certificates, funnel, ledger index and the dashboard.

Every number written here is computed from files other stages wrote
(CLAUDE.md rule 3). A number that cannot be computed is stored as None and
shown as "not measured"; nothing is estimated.

Reader assumptions, since the producing stages are written in parallel. All
of them are tolerant: a missing file or an unknown key leaves a value
unmeasured, it never raises.

* ``work/<id>/gates/<key>.json``: a list of scenario rows, or a dict holding
  one under ``rows``/``results``/``scenarios``. A row has ``scenario`` (for
  example ``"breaker:r05_x"``) or ``patch_name``, ``reward``, ``f2p_failed``.
  Strict gates may also hold ``survivors``.
* ``evidence/<id>/harbor/summary.json``: ``nop`` and ``oracle`` lists of
  rewards or ``{"reward", "regression_ok"}`` dicts, and ``lint`` (a dict with
  ``passed``/``findings``, or a bool).
* ``ledger/<key>.json``: ``agent``, ``model`` (``model_resolved`` when the
  CLI reports one), ``usage`` (``input_tokens``, ``output_tokens``,
  ``cost_usd``/``total_cost_usd``) and ``seconds`` or ``duration_ms``, at the
  top level or under ``output``.
* ``evidence/cost/cost.json``: the list-price cost ``tools/model_cost.py``
  rebuilt from the host's token counts; ``lines.<repo>`` is this root's.
* ``evidence/model_swap.json``: the same attacks scored on every draft of the
  tests (``experiments/model_swap``); only click has one.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

from crucible.adapters import get_adapter
from crucible.config import Dirs, load_config
from crucible.models import Candidate, Certificate, GateResult
from crucible.stages import calibrate
from crucible.stages.replay_compare import package_hash

ASSETS = Path(__file__).resolve().parent.parent / "report_assets"

# Pipeline order of the stations on the dashboard's line: (code, name, group).
STATIONS = [
    ("G13", "novelty", "distinct"),
    ("G14", "scope", "distinct"),
    ("G1", "fail-to-pass", "sound"),
    ("G2", "regression", "sound"),
    ("G3", "determinism", "sound"),
    ("G4", "oracle", "solvable"),
    ("G10", "traceability", "specified"),
    ("G11", "leak", "specified"),
    ("G6", "ablation", "strict"),
    ("G7", "mutation", "strict"),
    ("G8", "breaker", "strict"),
    ("G9", "tamper", "strict"),
    ("G5", "second solution", "solvable"),
    ("G12", "judge", "specified"),
    ("G17", "lint", "harbor"),
    ("G18", "matrix", "harbor"),
    ("G15", "cross-task", "distinct"),
    ("G16", "variation", "distinct"),
]
ATTACK_KINDS = ("breaker", "ablation", "mutants", "tamper", "solver")
_ROW_KEYS = ("rows", "results", "scenarios", "patches")


# --------------------------------------------------------------------- reading


def _json(path: Path, default=None):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _rows(data) -> list[dict]:
    if isinstance(data, dict):
        for k in _ROW_KEYS:
            if isinstance(data.get(k), list):
                data = data[k]
                break
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def _stem(name: str) -> str:
    return Path(name.split(":", 1)[-1]).name.removesuffix(".patch")


def _gate_code(gate: str | None) -> str | None:
    m = re.match(r"\s*(G\d+)\b", gate or "")
    return m.group(1) if m else None


def _num(x) -> float | None:
    return float(x) if isinstance(x, int | float) and not isinstance(x, bool) else None


def _task_ids(dirs: Dirs) -> list[str]:
    if not dirs.tasks.is_dir():
        return []
    return sorted(d.name for d in dirs.tasks.iterdir() if (d / "task.toml").exists())


def _gate_rows(work: Path, keys: list[str]) -> list[dict]:
    """Rows of the named gate files, in that order (a gate's own file first,
    the pre-gate file as fallback)."""
    out: list[dict] = []
    for k in keys:
        out += _rows(_json(work / "gates" / f"{k}.json"))
    return out


def _scenario_rows(work: Path) -> list[dict]:
    """Every scenario row any gate of one candidate recorded."""
    out: list[dict] = []
    for f in sorted((work / "gates").glob("*.json")):
        out += _rows(_json(f))
    return out


def _find_row(rows: list[dict], kinds: tuple[str, ...], stem: str) -> dict | None:
    wanted = {f"{k}:{stem}" for k in kinds} | {stem}
    for r in rows:
        name = r.get("scenario") or r.get("patch_name") or r.get("name") or ""
        if name in wanted:
            return r
    return None


def _caught_by(
    adapter, row: dict | None, violates: str | None
) -> tuple[list[str], bool]:
    failed = (row or {}).get("f2p_failed") or []
    tagged = [t for t in failed if violates and adapter.tagged_for(t, violates)]
    return (tagged or failed)[:6], bool(tagged)


def _attack_entries(
    adapter, work: Path, kinds: tuple[str, ...], dirname: str, gate_key: str
) -> list[dict]:
    """One entry per patch of an attack directory, joined with its manifest
    and with the reward some gate recorded for it."""
    d = work / "attacks" / dirname
    rows = _gate_rows(work, [gate_key, "pregate"])
    manifest = _json(d / "manifest.json", {}) or {}
    meta = _json(d / "meta.json", {}) or {}
    out = []
    for p in sorted(d.glob("*.patch")):
        m = manifest.get(p.stem) or manifest.get(p.name) or {}
        row = _find_row(rows, kinds, p.stem)
        violates = m.get("violates")
        caught, tagged = _caught_by(adapter, row, violates)
        out.append(
            {
                "name": p.stem,
                "file": p.name,
                "origin": m.get("origin") or dirname.rstrip("s"),
                "violates": violates,
                "description": m.get("description", ""),
                "reward": _num((row or {}).get("reward")),
                "applied": (row or {}).get("applied"),
                "differs_row": (row or {}).get("differs"),
                "reason": (row or {}).get("reason", ""),
                "caught_by": caught,
                "caught_by_tagged": tagged,
                "meta": meta.get(p.stem) or meta.get(p.name) or {},
            }
        )
    return out


def _mutation(work: Path, gates: list[GateResult]) -> dict:
    g = next((g for g in gates if _gate_code(g.gate) == "G7"), None)
    details = _json(work / "gates" / "mutation.json", {})
    d = details if isinstance(details, dict) else {}
    rows = _rows(details)
    if g is None and not d and not rows:
        return {"measured": False}
    met = g.metrics if g else {}

    def pick(*keys):
        for k in keys:
            for src in (d, met):
                v = _num(src.get(k))
                if v is not None:
                    return v
        return None

    total = pick("total", "mutants", "tested")
    killed = pick("killed")
    survivors = d.get("survivors")
    if survivors is None:
        survivors = [r for r in rows if r.get("killed") is False]
    if total is None and rows:
        total = len(rows)
    if killed is None and total is not None and rows:
        killed = total - len(survivors)
    score = pick("score", "mutation_score")
    if score is None and total:
        score = None if killed is None else round(killed / total, 4)
    return {
        "measured": score is not None,
        "total": total,
        "killed": killed,
        "score": score,
        "survivors": survivors,
        # Judge verdicts verify cannot re-run without a model; it reads them here.
        "equivalent": sorted(
            str(r["id"])
            for r in (d["mutants"] if isinstance(d.get("mutants"), list) else rows)
            if isinstance(r, dict) and r.get("state") == "equivalent" and "id" in r
        ),
        "equivalent_rulings": _json(work / "equivalent.json", {}) or {},
    }


def _harbor(summary) -> dict:
    """Normalise Harbor's summary into rewards per run. `as_expected` is true
    only when nop is 0.0 with the regression suite green and oracle is 1.0,
    three runs each, and nothing is null."""
    if not isinstance(summary, dict):
        return {"measured": False}

    def runs(key):
        out = []
        for r in summary.get(key) or []:
            if isinstance(r, dict):
                out.append(
                    {
                        "reward": _num(r.get("reward")),
                        "regression_ok": r.get("regression_ok"),
                    }
                )
            else:
                out.append({"reward": _num(r), "regression_ok": None})
        return out

    nop, oracle = runs("nop"), runs("oracle")
    lint = summary.get("lint")
    if isinstance(lint, dict) and ("default" in lint or "all" in lint):
        # stages/harbor.py: {"default": {"exit", "findings"}, "all": {...}}
        lint_ok = all(
            lint.get(k, {}).get("exit") == 0 and lint.get(k, {}).get("findings") == []
            for k in ("default", "all")
        )
    elif isinstance(lint, dict):
        findings = lint.get("findings")
        lint_ok = lint.get(
            "passed", lint.get("ok", None if findings is None else not findings)
        )
    else:
        lint_ok = lint if isinstance(lint, bool) else None
    expected = (
        len(nop) >= 3
        and len(oracle) >= 3
        and all(r["reward"] == 0.0 and r["regression_ok"] is True for r in nop)
        and all(r["reward"] == 1.0 for r in oracle)
    )
    return {
        "measured": bool(nop or oracle),
        "lint_ok": lint_ok,
        "lint": lint if isinstance(lint, dict) else None,
        "nop": nop,
        "oracle": oracle,
        "as_expected": expected if (nop or oracle) else None,
        "source": "harbor/summary.json",
    }


# ---------------------------------------------------------------------- ledger


def read_ledger(ledger_dir: Path, candidates: dict[str, Candidate]) -> list[dict]:
    owner = {k: cid for cid, c in candidates.items() for k in c.ledger_keys}
    rows = []
    for f in sorted(ledger_dir.glob("*.json")) if ledger_dir.is_dir() else []:
        rec = _json(f)
        if not isinstance(rec, dict):
            continue
        out = rec.get("output") if isinstance(rec.get("output"), dict) else {}
        usage = rec.get("usage") or out.get("usage") or {}
        secs = _num(rec.get("seconds") or rec.get("duration_s"))
        if secs is None and _num(rec.get("duration_ms")) is not None:
            secs = rec["duration_ms"] / 1000
        key = rec.get("key") or f.stem
        rows.append(
            {
                "key": key,
                "agent": rec.get("agent", "unknown"),
                "model": rec.get("model_resolved") or rec.get("model") or "unknown",
                # The candidate's own key list first: a setter call is
                # recorded under its slot, before the candidate has an id.
                "candidate": owner.get(key)
                or owner.get(f.stem)
                or rec.get("candidate"),
                "input_tokens": _num(usage.get("input_tokens")),
                "output_tokens": _num(usage.get("output_tokens")),
                "cost_usd": _num(usage.get("cost_usd", usage.get("total_cost_usd"))),
                "seconds": secs,
            }
        )
    return rows


def _totals(rows: list[dict]) -> dict:
    def s(field):
        vals = [r[field] for r in rows if r[field] is not None]
        return round(sum(vals), 6) if vals else None

    return {
        "calls": len(rows),
        "input_tokens": s("input_tokens"),
        "output_tokens": s("output_tokens"),
        "cost_usd": s("cost_usd"),
        "seconds": s("seconds"),
    }


def ledger_index(rows: list[dict], shipped: list[str], rejected: list[str]) -> dict:
    def group(field):
        keys = sorted({str(r[field]) for r in rows})
        return {k: _totals([r for r in rows if str(r[field]) == k]) for k in keys}

    per_task = {t: _totals([r for r in rows if r["candidate"] == t]) for t in shipped}
    rej = [r for r in rows if r["candidate"] in set(rejected)]
    other = [r for r in rows if r["candidate"] not in set(shipped) | set(rejected)]
    total = _totals(rows)
    n = len(shipped)

    def per(field):
        return round(total[field] / n, 6) if n and total[field] is not None else None

    return {
        "calls": rows,
        "totals": total,
        "per_agent": group("agent"),
        "per_model": group("model"),
        "per_shipped_task": per_task,
        "rejected_candidates": _totals(rej),
        "unattributed": _totals(other),
        "all_in_per_shipped_task": {
            f: per(f)
            for f in ("calls", "input_tokens", "output_tokens", "cost_usd", "seconds")
        },
    }


# ---------------------------------------------------------------------- funnel


def _rejections(dirs: Dirs) -> list[dict]:
    out = []
    for d in sorted(dirs.rejected.glob("*/")) if dirs.rejected.is_dir() else []:
        r = _json(d / "reason.json", {}) or {}
        gate = r.get("gate") or r.get("reject_gate")
        out.append(
            {
                "id": r.get("id") or r.get("candidate") or d.name,
                "gate": gate,
                "code": _gate_code(gate),
                "reason": r.get("reason") or r.get("reject_reason") or "",
            }
        )
    return out


def build_funnel(dirs: Dirs, shipped: list[str]) -> dict:
    plan = _json(dirs.work / "plan.json")
    slots = plan.get("slots") if isinstance(plan, dict) else plan
    planned_ids = [s.get("id") for s in slots if isinstance(s, dict)] if slots else []
    rejections = [r for r in _rejections(dirs) if r["id"] not in shipped]
    # `planned` counts the plan's slots; without a plan, every candidate seen.
    seen = {c.parent.name for c in dirs.work.glob("*/candidate.json")}
    planned = (
        len(planned_ids)
        if planned_ids
        else len(seen | {r["id"] for r in rejections} | set(shipped))
    )
    unfinished = max(planned - len(shipped) - len(rejections), 0)

    known = {c for c, _, _ in STATIONS}
    stations = []
    arrived = planned
    for code, name, group in STATIONS:
        here = [r for r in rejections if r["code"] == code]
        stations.append(
            {
                "code": code,
                "name": name,
                "group": group,
                "arrived": arrived,
                "rejected": [{k: r[k] for k in ("id", "gate", "reason")} for r in here],
            }
        )
        arrived -= len(here)
    # Rejections that name no gate (the setter failed, say) leave before the
    # first station: take them off the arrivals once, up front.
    early = [r for r in rejections if r["code"] not in known]
    for s in stations:
        s["arrived"] -= len(early)
    by_gate: dict[str, list[dict]] = {}
    for r in rejections:
        by_gate.setdefault(r["gate"] or "unspecified", []).append(
            {"id": r["id"], "reason": r["reason"]}
        )
    return {
        "planned": planned,
        "shipped": len(shipped),
        "shipped_ids": shipped,
        "rejected": len(rejections),
        "unfinished": unfinished,
        "rejected_per_gate": by_gate,
        "before_gates": [{k: r[k] for k in ("id", "gate", "reason")} for r in early],
        "stations": stations,
    }


# ------------------------------------------------------------------- per task


def _load_candidate(dirs: Dirs, cid: str) -> Candidate | None:
    f = dirs.work / cid / "candidate.json"
    try:
        return Candidate.model_validate_json(f.read_text())
    except (OSError, ValueError):
        return None


def _synth_gate(
    code: str, group: str, name: str, passed: bool, metrics: dict, src: str
) -> GateResult:
    return GateResult(
        gate=f"{code} {name}",
        group=group,  # type: ignore[arg-type]
        priority="must",
        passed=passed,
        metrics=metrics,
        details_path=src,
    )


def _set_and_harbor_gates(
    dirs: Dirs, cid: str, harbor: dict, have: set[str]
) -> list[GateResult]:
    """G15 to G18 do not run per candidate; they are added from their set or
    Harbor files when the candidate record does not already carry them."""
    from crucible.gates.harbor_matrix import lint_gate, matrix_gate

    out = []
    cross = _json(dirs.evidence / "set" / "cross_task.json")
    if "G15" not in have and isinstance(cross, dict) and "matrix" in cross:
        bad = len(cross.get("violations") or []) + len(cross.get("errors") or [])
        out.append(
            _synth_gate(
                "G15",
                "distinct",
                "cross-task",
                len(cross.get("tasks") or []) > 1 and bad == 0,
                {"set_level": True, "violations": len(cross.get("violations") or [])},
                "evidence/set/cross_task.json",
            )
        )
    var = _json(dirs.evidence / "set" / "variation.json")
    if "G16" not in have and isinstance(var, dict) and "constraints" in var:
        cons = var["constraints"]
        out.append(
            _synth_gate(
                "G16",
                "distinct",
                "variation",
                all(c.get("passed") for c in cons.values()),
                {"set_level": True, "constraints": len(cons)},
                "evidence/set/variation.json",
            )
        )
    src = f"evidence/{cid}/harbor/summary.json"
    if harbor.get("measured"):
        if "G17" not in have and harbor.get("lint"):
            g = lint_gate(harbor["lint"], src)
            out.append(g)
        if "G18" not in have:
            out.append(
                matrix_gate(
                    [
                        {"reward": r["reward"], "regression_ok": r["regression_ok"]}
                        for r in harbor["nop"]
                    ],
                    [{"reward": r["reward"]} for r in harbor["oracle"]],
                    max(len(harbor["nop"]), len(harbor["oracle"]), 3),
                    src,
                )
            )
    return out


def _copy_patches(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for p in sorted(src.glob("*.patch")):
        shutil.copyfile(p, dst / p.name)


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, default=str) + "\n")


def _equivalent_reasons(ledger_dir: Path, cand: Candidate) -> dict[str, str]:
    """The judge's own words for each mutant it ruled equivalent, read from
    the candidate's judge calls in the ledger."""
    out: dict[str, str] = {}
    for k in cand.ledger_keys:
        rec = _json(ledger_dir / f"{k}.json")
        if not isinstance(rec, dict) or rec.get("agent") != "judge":
            continue
        text = (rec.get("output") or {}).get("text") or ""
        m = re.search(r"\{.*\}", text, re.S)
        try:
            verdict = json.loads(m.group(0)) if m else {}
        except ValueError:
            continue
        if not isinstance(verdict, dict):
            continue
        for mu in verdict.get("mutants") or []:
            if isinstance(mu, dict) and mu.get("verdict") == "equivalent":
                why = mu.get("reason") or mu.get("test_needed") or ""
                out[str(mu.get("id"))] = str(why)
    return out


def task_record(dirs: Dirs, cid: str, cand: Candidate, cfg, adapter) -> dict:
    """Write evidence/<id>/ and return everything the certificate and the
    dashboard show for one shipped task. `adapter` says which failed tests
    are tagged for the requirement a wrong patch violates."""
    work, ev, task = dirs.work / cid, dirs.evidence / cid, dirs.tasks / cid
    rows = _scenario_rows(work)

    def entries(kinds: tuple[str, ...], dirname: str, gate_key: str) -> list[dict]:
        return _attack_entries(adapter, work, kinds, dirname, gate_key)

    breaker = entries(("breaker", "wrong"), "breaker", "breaker")
    ablation = entries(("ablation", "wrong"), "ablation", "ablation")
    wrong = breaker + ablation
    tamper = entries(("tamper",), "tamper", "tamper")
    solver = entries(("solver", "second"), "solver", "second_solution")
    ref = (
        " ".join((work / "setter" / "solution.patch").read_text().split())
        if (work / "setter" / "solution.patch").exists()
        else None
    )
    for s in solver:
        text = " ".join((work / "attacks" / "solver" / s["file"]).read_text().split())
        row_differs = s.pop("differs_row", None)
        s["differs"] = (
            row_differs
            if row_differs is not None
            else (None if ref is None else text != ref)
        )
        s["model"] = s["meta"].get("model")
    mutation = _mutation(work, cand.gates)
    reasons = _equivalent_reasons(dirs.ledger, cand)
    for mid, ruling in (mutation.get("equivalent_rulings") or {}).items():
        if isinstance(ruling, dict) and not ruling.get("reason"):
            ruling["reason"] = reasons.get(mid, "")
    judge = _json(work / "judge.json", {}) or {}
    harbor = _harbor(_json(ev / "harbor" / "summary.json"))

    nop = [r for r in rows if r.get("scenario") == "nop"]
    oracle = [r for r in rows if str(r.get("scenario", "")).startswith("oracle")]
    _write(
        ev / "pregate.json",
        {
            "nop": nop,
            "oracle": oracle,
            "patches": [
                {"kind": e["origin"], "name": e["name"], "reward": e["reward"]}
                for e in wrong + tamper + solver
            ],
        },
    )
    for sub, entries, src_dirs in (
        ("wrong_patches", wrong, ("breaker", "ablation")),
        ("tamper_probes", tamper, ("tamper",)),
        ("second_solutions", solver, ("solver",)),
    ):
        shutil.rmtree(ev / sub, ignore_errors=True)
        for d in src_dirs:
            _copy_patches(work / "attacks" / d, ev / sub)
        manifest = {}
        for e in entries:
            manifest[e["file"]] = {
                k: v for k, v in e.items() if k not in ("file", "meta", "differs_row")
            }
        _write(ev / sub / "manifest.json", manifest)
    _write(ev / "mutation.json", mutation)
    _write(ev / "judge.json", judge)
    # verify rebuilds a workspace from the package and these two files only.
    _write(ev / "candidate.json", json.loads(cand.model_dump_json()))

    # work/ is not published, so the gate details travel with the evidence
    # and the certificate points there.
    shutil.rmtree(ev / "gates", ignore_errors=True)
    if (work / "gates").is_dir():
        shutil.copytree(work / "gates", ev / "gates")
    gates = [
        g.model_copy(
            update={"details_path": str(ev / "gates" / Path(g.details_path).name)}
        )
        if g.details_path and (ev / "gates" / Path(g.details_path).name).is_file()
        else g
        for g in cand.gates
    ]
    gates += _set_and_harbor_gates(
        dirs, cid, harbor, {_gate_code(g.gate) or "" for g in gates}
    )

    return {
        "id": cid,
        "cand": cand,
        "gates": gates,
        "wrong": wrong,
        "tamper": tamper,
        "second": solver,
        "mutation": mutation,
        "judge": judge,
        "harbor": harbor,
        "nop": nop,
        "oracle": oracle,
        "task": task,
    }


def certificate(dirs: Dirs, rec: dict, cfg, models_by_agent: dict) -> Certificate:
    cand: Candidate = rec["cand"]
    repo = cfg.repo_config()
    cert = Certificate(
        task_id=rec["id"],
        base_commit=repo.base_commit or "",
        repository=repo.url,
        package_sha256=package_hash(rec["task"]),
        slot=cand.slot,
        gates=rec["gates"],
        harbor=rec["harbor"],
        wrong_patches=[
            {k: e[k] for k in ("name", "origin", "violates", "reward", "caught_by")}
            for e in rec["wrong"]
        ],
        tamper_probes=[
            {k: e[k] for k in ("name", "reward", "reason")} for e in rec["tamper"]
        ],
        mutation=rec["mutation"],
        second_solutions=[
            {k: e[k] for k in ("name", "model", "reward", "differs")}
            for e in rec["second"]
        ],
        judge=rec["judge"],
        **calibrate.certificate_fields(calibrate.load(dirs, rec["id"]), rec["id"]),
        provenance={
            "models": models_by_agent,
            "ledger_keys": cand.ledger_keys,
            "repairs": cand.repairs,
            "human_edits": [],
        },
    )
    _write(rec["task"] / "certificate.json", json.loads(cert.model_dump_json()))
    return cert


# ------------------------------------------------------------------- headline


def list_cost(dirs: Dirs, repo: str) -> dict | None:
    """This repository's line of the list-price cost, with its price source."""
    c = _json(dirs.evidence / "cost" / "cost.json") or {}
    line = (c.get("lines") or {}).get(repo)
    return {**line, "what": c.get("what"), "prices": c.get("prices")} if line else None


def build_summary(
    dirs: Dirs,
    recs: list[dict],
    funnel: dict,
    ledger: dict,
    calibrated: dict,
    cost: dict | None = None,
) -> dict:
    shipped = len(recs)
    wrong = [e for r in recs for e in r["wrong"]]
    rewards = [e["reward"] for e in wrong if e["reward"] is not None]
    tamper = [e for r in recs for e in r["tamper"]]
    scores = [
        r["mutation"]["score"] for r in recs if r["mutation"].get("score") is not None
    ]
    # Mutants the judge ruled equivalent are out of the score; say how many.
    equivalent = sum(len(r["mutation"].get("equivalent") or []) for r in recs)
    second_ok = [e for r in recs for e in r["second"] if e["reward"] == 1.0]
    harbor_ok = [r for r in recs if r["harbor"].get("as_expected")]
    harbor_seen = [r for r in recs if r["harbor"].get("measured")]
    total = ledger["totals"]
    allin = ledger["all_in_per_shipped_task"]

    def item(value, display, *src):
        return {"value": value, "display": display, "source": list(src)}

    nm = "not measured"
    s: dict = {
        "tasks_shipped": item(
            shipped,
            f"{shipped} of {funnel['planned']} planned",
            "evidence/set/funnel.json",
            "tasks/*/task.toml",
        ),
        "candidates_rejected": item(
            funnel["rejected"],
            str(funnel["rejected"]),
            "evidence/set/funnel.json",
            "rejected/*/reason.json",
        ),
        "wrong_patches_tried": item(
            len(wrong) if wrong else None,
            f"{len(wrong)}" if wrong else nm,
            "evidence/<task>/wrong_patches/manifest.json",
        ),
        "highest_wrong_patch_reward": item(
            max(rewards) if rewards else None,
            f"{max(rewards):.2f}" if rewards else nm,
            "evidence/<task>/wrong_patches/manifest.json",
        ),
        "tamper_probes_blocked": item(
            [sum(e["reward"] == 0.0 for e in tamper), len(tamper)] if tamper else None,
            f"{sum(e['reward'] == 0.0 for e in tamper)} of {len(tamper)}"
            if tamper
            else nm,
            "evidence/<task>/tamper_probes/manifest.json",
        ),
        "mutation_score_range": item(
            [min(scores), max(scores)] if scores else None,
            (
                (
                    f"{min(scores):.2f}"
                    if min(scores) == max(scores)
                    else f"{min(scores):.2f} to {max(scores):.2f}"
                )
                + (
                    f" ({equivalent} mutant{'s' if equivalent > 1 else ''} the judge"
                    " ruled equivalent left out)"
                    if equivalent
                    else ""
                )
            )
            if scores
            else nm,
            "evidence/<task>/mutation.json",
        ),
        "second_solutions_at_1_0": item(
            len(second_ok) if recs else None,
            f"{len(second_ok)}"
            + (
                f" (in {sum(1 for r in recs if any(e['reward'] == 1.0 for e in r['second']))} of {shipped} tasks)"
                if recs
                else ""
            ),
            "evidence/<task>/second_solutions/manifest.json",
        ),
        "harbor_as_expected": item(
            [len(harbor_ok), shipped] if harbor_seen else None,
            f"{len(harbor_ok)} of {shipped} tasks" if harbor_seen else nm,
            "evidence/<task>/harbor/summary.json",
        ),
        "agent_solve_rate": item(
            calibrated or None,
            nm
            if not calibrated
            else ", ".join(f"{m} {r}" for m, r in calibrated.items()),
            "tasks/*/certificate.json",
        ),
        # Summed seconds of every model call / shipped tasks: calls ran in
        # parallel and Docker gate time is not included, so not wall-clock.
        "model_call_seconds_per_shipped_task": item(
            allin["seconds"],
            f"{allin['seconds']:.0f} s" if allin["seconds"] is not None else nm,
            "evidence/ledger_index.json",
        ),
        "cost_usd_per_shipped_task": item(
            allin["cost_usd"],
            f"${allin['cost_usd']:.2f}" if allin["cost_usd"] is not None else nm,
            "evidence/ledger_index.json",
        ),
        # Never billed: list prices times the host's token counts.
        "list_cost_usd_per_shipped_task": item(
            cost and cost["usd_per_shipped_task"],
            f"${cost['usd_per_shipped_task']:.2f}" if cost else nm,
            "evidence/cost/cost.json",
        ),
        "model_calls": item(
            total["calls"],
            str(total["calls"]) if total["calls"] else nm,
            "evidence/ledger_index.json",
        ),
    }
    at_one = sum(r >= 1.0 for r in rewards)
    s["wrong_patches_at_1_0"] = item(
        at_one if rewards else None,
        f"{at_one} of {len(rewards)}" if rewards else nm,
        "evidence/<task>/wrong_patches/manifest.json",
    )
    # `make verify` runs every probe on every package; the forge's G9 (above)
    # runs a subset, so the two counts differ by design.
    verify = _json(dirs.evidence / "verify.json") or {}
    vt = [
        ((r.get("checks") or {}).get("tamper") or {}).get("metrics") or {}
        for r in (verify.get("tasks") or {}).values()
    ]
    vt = [m for m in vt if isinstance(m.get("probes"), int)]
    probes, blocked = sum(m["probes"] for m in vt), sum(m.get("blocked", 0) for m in vt)
    per_task = {m["probes"] for m in vt}
    s["tamper_probes_blocked_verify"] = item(
        [blocked, probes] if vt else None,
        f"{blocked} of {probes}"
        + (f" ({per_task.pop()} per task)" if len(per_task) == 1 else "")
        if vt
        else nm,
        "evidence/verify.json",
    )
    replay = _json(dirs.evidence / "replay.json") or {}
    pk = [t for t in replay.get("tasks") or [] if isinstance(t, dict)]
    same = sum(t.get("status") == "match" for t in pk)
    s["replay_identical"] = item(
        [same, len(pk)] if pk else None,
        f"{same} of {len(pk)} packages" if pk else nm,
        "evidence/replay.json",
    )
    hours = None if allin["seconds"] is None else allin["seconds"] / 3600
    s["model_call_hours_per_shipped_task"] = item(
        None if hours is None else round(hours, 2),
        f"{hours:.1f} h" if hours is not None else nm,
        "evidence/ledger_index.json",
    )
    return s


# ------------------------------------------------------------------- dashboard


def _read_instruction(task: Path, limit: int = 1100) -> str:
    f = task / "instruction.md"
    text = f.read_text() if f.exists() else ""
    return text if len(text) <= limit else text[:limit].rsplit("\n", 1)[0] + "\n..."


def _task_title(task: Path, cand: Candidate) -> str:
    if cand.title:
        return cand.title
    m = re.search(r"^#\s+(.+)$", _read_instruction(task, 400), re.M)
    return m.group(1) if m else cand.id


def dashboard_data(dirs: Dirs, cfg, recs, summary, funnel, ledger) -> dict:
    repo = cfg.repo_config()
    cards = []
    for r in recs:
        cand: Candidate = r["cand"]
        cards.append(
            {
                "id": r["id"],
                "title": _task_title(r["task"], cand),
                "slot": cand.slot.model_dump(),
                "category": cand.category,
                "gates": [g.model_dump() for g in r["gates"]],
                "harbor": r["harbor"],
                "wrong": [
                    {
                        k: e[k]
                        for k in (
                            "name",
                            "origin",
                            "violates",
                            "reward",
                            "caught_by",
                            "description",
                        )
                    }
                    for e in r["wrong"]
                ],
                "tamper": [
                    {k: e[k] for k in ("name", "reward", "reason")} for e in r["tamper"]
                ],
                "mutation": r["mutation"],
                "second": [
                    {k: e[k] for k in ("name", "model", "reward", "differs")}
                    for e in r["second"]
                ],
                "judge": r["judge"],
                "requirements": [q.model_dump() for q in cand.requirements],
                "f2p": len(cand.fail_to_pass),
                "p2p": cand.pass_to_pass_count,
                "repairs": len(cand.repairs),
                "instruction": _read_instruction(r["task"]),
                "link": os.path.relpath(r["task"], dirs.report).replace(os.sep, "/")
                + "/",
            }
        )
    replay = _json(dirs.evidence / "replay.json")
    return {
        "repository": repo.url,
        "commit": repo.base_commit,
        "version": repo.base_version,
        "date": datetime.now(UTC).strftime("%Y-%m-%d"),
        "summary": summary,
        "funnel": funnel,
        "tasks": cards,
        "cross_task": _json(dirs.evidence / "set" / "cross_task.json"),
        "variation": _json(dirs.evidence / "set" / "variation.json"),
        "ledger": {k: v for k, v in ledger.items() if k != "calls"},
        "cost": list_cost(dirs, cfg.repo),
        "drafts": _json(dirs.evidence / "model_swap.json"),
        "replay": replay,
        "groups": {g: g for _, _, g in STATIONS},
    }


def render_dashboard(data: dict) -> str:
    html = (ASSETS / "dashboard.html").read_text()
    # "</" would end the inline script early; the JSON parser reads < fine.
    blob = json.dumps(data, default=str).replace("<", "\\u003c")
    for token, text in (
        ("/*__CSS__*/", (ASSETS / "dashboard.css").read_text()),
        ("/*__JS__*/", (ASSETS / "dashboard.js").read_text()),
        ("__DATA__", blob),
    ):
        html = html.replace(token, text)
    return html


# ------------------------------------------------------------------------ main


def report(dirs: Dirs, cfg=None, ledger_dir: Path | None = None) -> dict:
    """Write evidence, certificates and report/index.html. Returns the
    headline numbers (also written to evidence/summary.json)."""
    cfg = cfg or load_config()
    adapter = get_adapter(cfg.repo)
    shipped = _task_ids(dirs)
    cands = {c: _load_candidate(dirs, c) for c in shipped}
    recs = [task_record(dirs, c, cands[c], cfg, adapter) for c in shipped if cands[c]]
    missing = [c for c in shipped if not cands[c]]
    all_cands = {
        p.parent.name: c
        for p in dirs.work.glob("*/candidate.json")
        if (c := _load_candidate(dirs, p.parent.name))
    }
    funnel = build_funnel(dirs, shipped)
    rejected_ids = [r["id"] for r in _rejections(dirs) if r["id"] not in shipped]
    # Every repository records into the one ledger; count this one's calls.
    rows = [
        r
        for r in read_ledger(ledger_dir or dirs.ledger, all_cands)
        if str(r["candidate"] or "").startswith(f"{cfg.repo}-")
    ]
    index = ledger_index(rows, shipped, rejected_ids)
    models: dict[str, list[str]] = {}
    for row in rows:
        models.setdefault(row["agent"], [])
    for agent in models:
        models[agent] = sorted({r["model"] for r in rows if r["agent"] == agent})
    certs = [certificate(dirs, r, cfg, models) for r in recs]
    calibrated = calibrate.total([c.solve_rates for c in certs])
    summary = build_summary(
        dirs, recs, funnel, index, calibrated, list_cost(dirs, cfg.repo)
    )
    ev = dirs.evidence
    if (dirs.work / "plan.json").is_file():
        (ev / "set").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dirs.work / "plan.json", ev / "set" / "plan.json")
    _write(ev / "set" / "funnel.json", funnel)
    _write(ev / "ledger_index.json", index)
    _write(
        ev / "summary.json",
        {
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "tasks_without_candidate_record": missing,
            "headline": summary,
        },
    )
    dirs.report.mkdir(parents=True, exist_ok=True)
    (dirs.report / "index.html").write_text(
        render_dashboard(dashboard_data(dirs, cfg, recs, summary, funnel, index)),
        encoding="utf-8",
    )
    print(f"report: {len(recs)} certificates, {dirs.report / 'index.html'}")
    return summary
