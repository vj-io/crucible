"""F4-F13: turn planned slots into candidates and run each through the
gates, the attack agents and the repair loop.

Order per candidate: setter -> novelty + scope (fail: reject, no repair) ->
lists (G1-G3) -> pre-gate -> traceability + leak -> tamper -> ablator +
ablation -> mutation -> breaker + breaker gate -> solver + second solution
-> judge + judge gate. A failure in the lists or the pre-gate stops the
round at once (later scores would be meaningless); every other failure is
collected, so one repair call per round sees all of them. Repair then
re-runs everything from the lists. After the last round a failing Must
gate rejects; failing Should gates are kept in the record.

Setters run in waves of `candidates_in_parallel`, in plan order, and each
setter is told the titles taken by earlier waves. That keeps every prompt,
and so every ledger key, the same in a replay. All state of a candidate is
in work/<id>/candidate.json; re-running forge skips finished candidates and
restarts drafts (their agent calls come back from the ledger).
"""

from __future__ import annotations

import importlib
import json
import re
import shutil
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from crucible.agents import runner
from crucible.config import ROOT, Config, Dirs
from crucible.ledger import LedgerMiss
from crucible.models import Candidate, GateResult, Slot
from crucible.stages import codemap
from crucible.stages import plan as plan_stage
from crucible.verifier import canary_nonce
from crucible.workspace import Workspace

# Functions other modules own, imported when used (contract: docs/CONTRACTS.md).
CALLS = {
    "novelty": ("crucible.gates.novelty", "run"),
    "scope": ("crucible.gates.scope", "run"),
    "lists": ("crucible.stages.lists", "derive_lists"),
    "pregate": ("crucible.gates.pregate", "run"),
    "traceability": ("crucible.gates.traceability", "run"),
    "leak": ("crucible.gates.leak", "run"),
    "tamper": ("crucible.gates.tamper", "run"),
    "ablation": ("crucible.gates.ablation", "run"),
    "mutation": ("crucible.gates.mutation", "run"),
    "breaker": ("crucible.gates.breaker", "run"),
    "second_solution": ("crucible.gates.second_solution", "run"),
    "judge": ("crucible.gates.judge", "run"),
}
AGENTS = {
    name: (f"crucible.agents.{name}", "run")
    for name in ("setter", "ablator", "breaker", "solver", "judge", "repair")
}
# Failures the repair agent cannot fix: the tamper probes test the verifier,
# and a solver failure reaches repair only as the judge's spec-gap verdicts.
NOT_REPAIRED = {"G5", "G9"}
# The order a round reports its failures in; it is part of the repair prompt
# and so of the repair call's ledger key.
ROUND_ORDER = ("G10", "G11", "G9", "G6", "G8", "G7", "G5", "G12")
SPEC_ONLY = (
    "### Instruction-only repair\n\n"
    "This repair runs after the closing round. The tests and the reference"
    " implementation are final: only `crucible_out/instruction.md` and"
    " `crucible_out/requirements.json` are kept from this round, and any other"
    " change is discarded. Make the instruction state, as specifically as the"
    " tests, every behaviour the judge's reasons below call unclear,"
    " contradictory or unjustified. Do not remove behaviour the tests check."
)
STRICT_DETAILS = {"G6": "ablation", "G7": "mutation", "G8": "breaker"}
SURVIVOR_DIRS = {"ablation": "ablation", "mutation": "mutants", "breaker": "breaker"}


def _call(key: str, table: dict = CALLS):
    mod, attr = table[key]
    return getattr(importlib.import_module(mod), attr)


def _say(cid: str, msg: str) -> None:
    print(f"[forge] {cid}: {msg}", file=sys.stderr, flush=True)


class Reject(Exception):
    def __init__(self, gate: str, reason: str) -> None:
        super().__init__(f"{gate}: {reason}")
        self.gate, self.reason = gate, reason


def _code(g: GateResult) -> str:
    return g.gate.split()[0]


def _reason(g: GateResult) -> str:
    m = g.metrics
    why = m.get("reason") or m.get("reasons") or g.skipped
    return str(why) if why else f"{g.gate} failed: {json.dumps(runner.stable(m))}"


def _details(g: GateResult, ws: Workspace, key: str | None = None) -> object:
    path = ROOT / g.details_path if g.details_path else None  # stored relative
    if (path is None or not path.exists()) and key:
        path = ws.gate_file(key)
    if path is None or not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return None


def _survivors(g: GateResult, ws: Workspace) -> list[dict]:
    key = STRICT_DETAILS.get(_code(g))
    d = _details(g, ws, key) if key else None
    return list(d.get("survivors") or []) if isinstance(d, dict) else []


# Metrics that depend on upstream HEAD, which moves between a run and a replay.
_UNSTABLE_METRICS = {"nearest_existing"}


def gate_lines(gates: list[GateResult]) -> str:
    def metrics(g: GateResult) -> str:
        m = {k: v for k, v in g.metrics.items() if k not in _UNSTABLE_METRICS}
        return runner.prompt_json(m, 600).replace("\n", " ")

    return (
        "\n".join(
            f"- {g.gate} ({g.priority}): {'pass' if g.passed else 'FAIL'} {metrics(g)}"
            for g in gates
        )
        or "- none"
    )


def reject(
    dirs: Dirs, ws: Workspace, cand: Candidate, gate: str, reason: str, rnd: int | str
):
    """Mark `cand` rejected and keep the evidence in rejected/<id>/."""
    cand.status, cand.reject_gate, cand.reject_reason = "rejected", gate, reason
    dest = dirs.rejected / cand.id
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    (dest / "reason.json").write_text(
        json.dumps(
            {
                "id": cand.id,
                "slot": cand.slot.model_dump(),
                "gate": gate,
                "reason": reason,
                "round": rnd,
                "repairs": cand.repairs,
                "gates": [
                    {"gate": g.gate, "passed": g.passed, "metrics": g.metrics}
                    for g in cand.gates
                ],
            },
            indent=1,
        )
        + "\n"
    )
    if ws.setter.exists():
        shutil.copytree(ws.setter, dest / "setter")
    ws.save(cand)
    _say(cand.id, f"rejected at {gate}: {reason}")


class _Pipeline:
    """One candidate's run through the gates and the repair loop."""

    def __init__(
        self, adapter, cfg: Config, dirs: Dirs, ws: Workspace, cand: Candidate
    ):
        self.adapter, self.cfg, self.dirs, self.ws, self.cand = (
            adapter,
            cfg,
            dirs,
            ws,
            cand,
        )
        self.latest: dict[str, GateResult] = {g.gate: g for g in cand.gates}
        self.round = 0
        self.equivalent: set[str] = set()

    # --- bookkeeping -------------------------------------------------------

    def record(self, results: GateResult | list[GateResult]) -> list[GateResult]:
        results = results if isinstance(results, list) else [results]
        for g in results:
            self.latest.pop(g.gate, None)  # keep execution order
            self.latest[g.gate] = g
        self.cand.gates = list(self.latest.values())
        self.ws.save(self.cand)
        return results

    def agent(self, name: str, *args, **kw) -> dict:
        budget = self.cfg.budgets.model_calls_per_candidate
        if len(self.cand.ledger_keys) >= budget:
            raise Reject("budget", f"model call budget of {budget} reached")
        try:
            rec = _call(name, AGENTS)(*args, **kw)
        except LedgerMiss as e:
            raise Reject(name, f"ledger miss in replay ({e})") from e
        self.cand.ledger_keys.append(rec["key"])
        log = self.ws.root / "agent_calls.json"
        calls = json.loads(log.read_text()) if log.exists() else []
        calls.append(
            {
                "agent": name,
                "round": self.round,
                "key": rec["key"],
                "ok": rec["ok"],
                "error": rec.get("error"),
                "cached": rec.get("cached"),
                "model_resolved": rec.get("model_resolved"),
            }
        )
        log.write_text(json.dumps(calls, indent=1) + "\n")
        self.ws.save(self.cand)
        if not rec["ok"]:
            _say(self.cand.id, f"{name} failed: {rec.get('error')}")
        return rec

    def refresh(self) -> None:
        """Re-read what a repair may have changed in ws.setter."""
        cand, meta = self.cand, json.loads(self.ws.meta_file.read_text())
        cand.requirements = self.ws.requirements()
        cand.title = str(meta.get("title", cand.title))
        cand.summary = str(meta.get("summary", cand.summary))
        cand.changed_symbols = [str(s) for s in meta.get("changed_symbols") or []]
        cand.novelty_probes = [str(s) for s in meta.get("novelty_probes") or []]
        cand.expected_changes = _expected(meta.get("expected_changes"))

    # --- the run -----------------------------------------------------------

    def run(self) -> Candidate:
        cfg, cand = self.cfg, self.cand
        try:
            for key, args in (
                ("novelty", (self.adapter, cand, self.ws)),
                ("scope", (self.adapter, cand, self.ws, cfg)),
            ):
                (g,) = self.record(_call(key)(*args))
                if not g.passed:
                    raise Reject(g.gate, _reason(g))
            last = cfg.budgets.repair_rounds
            for rnd in range(last + 1):
                self.round = rnd
                _say(cand.id, f"round {rnd}")
                failures = self.attempt(rnd)
                if not failures or rnd == last:
                    break
                self.repair(rnd + 1, failures)
            if cfg.budgets.closing_round:
                self.close()
            self.finish()
        except Reject as e:
            reject(self.dirs, self.ws, cand, e.gate, e.reason, self.round)
        return cand

    def finish(self) -> None:
        """After the last round a failing Must gate rejects; failing Should
        gates stay in the record."""
        cand = self.cand
        failed_musts = [g for g in cand.gates if g.priority == "must" and not g.passed]
        if failed_musts:
            raise Reject(failed_musts[0].gate, _reason(failed_musts[0]))
        cand.status, cand.reject_gate, cand.reject_reason = "shipped", None, None
        self.ws.save(cand)
        _say(cand.id, "shipped")

    def open_failures(self) -> list[GateResult]:
        """Repairable failures still on record, in the order a round reports
        them. Computed from the record alone, so the closing round asks the
        same question whether it runs inside forge or later on its own."""
        by_code = {_code(g): g for g in self.latest.values()}
        out = []
        for code in ROUND_ORDER:
            g = by_code.get(code)
            if g is None or g.passed or code in NOT_REPAIRED:
                continue
            if code in ("G7", "G8") and not _survivors(g, self.ws):
                continue
            out.append(g)
        return out

    def close(self) -> None:
        """Closing round: the last breaker round's survivors (and any other
        open repairable failure) get one more repair, then every gate runs
        again on the attack patches already collected. No new breaker or
        solver call, so the attack set is final and every known wrong patch
        is scored against the tests that ship."""
        failures = self.open_failures()
        if not failures:
            return
        rnd = self.cfg.budgets.repair_rounds + 1
        self.repair(rnd, failures)
        self.round = rnd
        _say(self.cand.id, f"closing round {rnd}")
        self.attempt(rnd, closing=True)
        judge = self.latest.get("G12 judge")
        # Only for a task that will ship: a failed Must gate rejects it in
        # finish(), and this repair must not become a third try at that gate.
        failed_musts = any(
            g.priority == "must" and not g.passed for g in self.cand.gates
        )
        if judge is not None and not judge.passed and not failed_musts:
            self.spec_repair(rnd + 1, judge)

    def spec_repair(self, rnd: int, judge: GateResult) -> None:
        """The closing round's tests are final, and its judge runs after the
        last repair. A gap it finds between the instruction and the tests is
        closed in the instruction alone; then the gates that read the
        instruction, and the judge, run again."""
        _say(self.cand.id, f"instruction repair {rnd}")
        self.repair(rnd, [judge], spec_only=True)
        self.round = rnd
        self.refresh()
        cand, ws, cfg = self.cand, self.ws, self.cfg
        self.record(_call("traceability")(cand, ws))
        self.record(_call("leak")(cand, ws, cfg.gates.leak["max_shared_line_chars"]))
        self._judge(rnd, self.latest["G5 second solution"], self.latest["G7 mutation"])

    def attempt(self, rnd: int, closing: bool = False) -> list[GateResult]:
        """One round. Returns the failures repair should see (empty: done).
        A closing round scores the existing breaker and solver patches and
        makes no new breaker or solver call."""
        a, ws, cand, cfg = self.adapter, self.ws, self.cand, self.cfg
        self.refresh()
        runs = cfg.gates.determinism_runs
        for key in ("lists", "pregate"):
            results = self.record(_call(key)(a, ws, cand, runs))
            if key == "lists":
                cand.fail_to_pass = _read_list(ws.tests / "fail_to_pass.json")
                cand.pass_to_pass_count = len(
                    _read_list(ws.tests / "pass_to_pass.json")
                )
                cand.canary = _read_list(ws.tests / "canary.json")
                ws.save(cand)
            failed = [g for g in results if not g.passed]
            if failed:
                return failed
        round_gates = []
        round_gates += self.record(_call("traceability")(cand, ws))
        round_gates += self.record(
            _call("leak")(cand, ws, cfg.gates.leak["max_shared_line_chars"])
        )
        # The canary-evasion probes (t7-t9) came after this run's judge calls,
        # whose prompts carry this gate's metrics; adding them here would
        # void every recorded judge call. They test the verifier, which is the
        # same file in every task: `make verify` runs them on every shipped
        # package (docs/DECISIONS.md).
        round_gates += self.record(
            _call("tamper")(
                a, ws, cand, cfg.gates.tamper["settle_seconds"], evasion=False
            )
        )
        self.agent("ablator", a, cfg, ws, cand, rnd)
        round_gates += self.record(_call("ablation")(a, ws, cand))
        mutation = self.record(self._mutation())[0]
        if not closing:
            self.agent("breaker", a, cfg, ws, cand, rnd)
        round_gates += self.record(
            _call("breaker")(a, ws, cand, cfg.gates.breaker["min_patches"])
        )
        second = _call("second_solution")(a, ws, cand) if closing else self._solve()
        self.record(second)
        judge = self._judge(rnd, second, mutation)
        mutation = self.latest[mutation.gate]
        round_gates += [mutation, second, judge]
        failures = []
        for g in round_gates:
            if g.passed or _code(g) in NOT_REPAIRED:
                continue
            if _code(g) in ("G7", "G8") and not _survivors(g, ws):
                if g.priority == "must":
                    raise Reject(g.gate, _reason(g))  # nothing a test could kill
                continue  # too few breaker patches: recorded, not repairable
            failures.append(g)
        return failures

    def _mutation(self) -> GateResult:
        kw = {"equivalent": set(self.equivalent)} if self.equivalent else {}
        return _call("mutation")(self.adapter, self.ws, self.cand, self.cfg, **kw)

    def _solve(self) -> GateResult:
        d = self.ws.attacks("solver")
        if d.exists():
            shutil.rmtree(d)
        g = None
        for n in range(1, self.cfg.agents.solver_attempts + 1):
            self.agent("solver", self.adapter, self.cfg, self.ws, self.cand, n)
            g = _call("second_solution")(self.adapter, self.ws, self.cand)
            if g.passed:
                break
        return g

    def _judge(self, rnd: int, second: GateResult, mutation: GateResult) -> GateResult:
        ws = self.ws
        nearest = self._nearest()
        survivors = _survivors(mutation, ws)
        self.agent(
            "judge",
            self.adapter,
            self.cfg,
            ws,
            self.cand,
            rnd,
            gates=gate_lines(list(self.latest.values())),
            nearest=", ".join(nearest) if nearest else "(none found)",
            solver_failures=self._solver_failures(second),
            survivors=self._survivor_text(survivors, "mutation")
            if survivors
            else "None.",
        )
        (g,) = self.record(
            _call("judge")(ws, self.cand, self.cfg.gates.judge["min_score"])
        )
        verdict = (
            json.loads(ws.judge_file.read_text()) if ws.judge_file.exists() else {}
        )
        for field, bad in (("novelty", "duplicate"), ("bug_fix", "bug-fix")):
            v = verdict.get(field)
            if isinstance(v, dict) and v.get("verdict") == bad:
                raise Reject(
                    g.gate, f"judge {field} verdict: {bad}: {v.get('reason', '')}"
                )
        rulings = {
            # The judge's schema puts the "why" of a verdict in test_needed.
            str(m.get("id")): {
                "round": rnd,
                "reason": str(m.get("reason") or m.get("test_needed") or ""),
            }
            for m in verdict.get("mutants") or []
            if isinstance(m, dict) and m.get("verdict") == "equivalent"
        }
        equivalent = set(rulings)
        new = equivalent - self.equivalent
        self.equivalent |= equivalent
        if new:
            # A later judge round may not list it again, so the ruling that
            # took a mutant out of the score is kept for the evidence.
            f = ws.root / "equivalent.json"
            kept = json.loads(f.read_text()) if f.exists() else {}
            kept.update({k: rulings[k] for k in new})
            f.write_text(json.dumps(kept, indent=1) + "\n")
        if not mutation.passed and new & {s.get("name") for s in survivors}:
            self.record(self._mutation())  # equivalent mutants leave the score
        return g

    def _nearest(self) -> list[str]:
        """Closest existing names, at the baseline commit: the upstream HEAD
        a replay sees may have moved, and this text is part of a ledger key."""
        names = list(
            dict.fromkeys([*self.cand.novelty_probes, *self.cand.changed_symbols])
        )
        mod = importlib.import_module(CALLS["novelty"][0])
        if hasattr(mod, "nearest_existing"):
            return mod.nearest_existing(
                self.adapter, names, ref=self.adapter.base_commit
            )
        g13 = self.latest.get("G13 novelty")
        d = _details(g13, self.ws, "novelty") if g13 else None
        return list(d.get("nearest_existing") or []) if isinstance(d, dict) else []

    def _solver_failures(self, second: GateResult) -> str:
        if second.passed:
            return "None: an independent solution scored 1.0."
        d = _details(second, self.ws, "second_solution")
        rows = d.get("patches", []) if isinstance(d, dict) else []
        lines = [
            f"- attempt `{r.get('name')}`: reward {r.get('reward')}; failed tests:"
            f" {', '.join(r.get('f2p_failed') or []) or 'none'}"
            + (f"; {r.get('reason')}" if r.get("reward") is None else "")
            for r in rows
        ] or ["- the solver produced no patch"]
        notes = self.ws.attacks("solver") / "AMBIGUITIES.md"
        if notes.exists():
            lines += ["", "The solver's AMBIGUITIES.md:", "", notes.read_text().strip()]
        return runner.scrub("\n".join(lines))

    def _survivor_text(self, survivors: list[dict], key: str) -> str:
        out = []
        for s in survivors:
            out.append(
                f"- `{s.get('name')}` (violates {s.get('violates')}, reward"
                f" {s.get('reward')}): {s.get('description', '')}"
            )
            patch = self.ws.attacks(SURVIVOR_DIRS[key]) / f"{s.get('name')}.patch"
            if patch.is_file():
                text = patch.read_text()
                text = text if len(text) <= 3000 else text[:3000] + "\n... (truncated)"
                out.append(f"\n```diff\n{text}\n```\n")
        return runner.scrub("\n".join(out))

    def repair(
        self, rnd: int, failures: list[GateResult], spec_only: bool = False
    ) -> None:
        parts = [SPEC_ONLY] if spec_only else []
        for g in failures:
            parts.append(
                f"### {g.gate} ({g.priority})\n\nMetrics: {runner.prompt_json(g.metrics, 1500)}"
            )
            key = STRICT_DETAILS.get(_code(g))
            survivors = _survivors(g, self.ws)
            if key and survivors:
                parts.append(
                    "Survivors (each is a complete wrong implementation):\n\n"
                    + self._survivor_text(survivors, key)
                )
            else:
                d = _details(g, self.ws)
                if d is not None:
                    parts.append(f"Details:\n\n```json\n{runner.prompt_json(d)}\n```")
        _say(self.cand.id, f"repair round {rnd}: {', '.join(g.gate for g in failures)}")
        self.agent(
            "repair",
            self.adapter,
            self.cfg,
            self.ws,
            self.cand,
            rnd,
            [g.gate for g in failures],
            "\n\n".join(parts),
            **({"spec_only": True} if spec_only else {}),
        )
        self.ws.save(self.cand)


def _read_list(p: Path) -> list[str]:
    return json.loads(p.read_text()) if p.exists() else []


def _expected(raw) -> list[dict[str, str]]:
    out = []
    for e in raw or []:
        if isinstance(e, dict):
            out.append({str(k): str(v) for k, v in e.items()})
        else:
            out.append({"test": str(e), "why": ""})
    return out


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "task"


def _existing(dirs: Dirs) -> dict[str, Candidate]:
    """slot id -> the newest candidate already under work/ for it."""
    found: dict[str, tuple[float, Candidate]] = {}
    for f in dirs.work.glob("*/candidate.json"):
        cand = Candidate.model_validate_json(f.read_text())
        t = f.stat().st_mtime
        if cand.slot.id not in found or t > found[cand.slot.id][0]:
            found[cand.slot.id] = (t, cand)
    return {k: v[1] for k, v in found.items()}


def _taken(
    dirs: Dirs, current: dict[str, Candidate], slot_ids: list[str]
) -> list[dict]:
    """Titles and symbols the setters of earlier waves chose, in plan order,
    from their first output (origin.json): later repairs do not change it."""
    taken = []
    for sid in slot_ids:
        origin = dirs.work / current[sid].id / "origin.json" if sid in current else None
        if origin is not None and origin.exists():
            o = json.loads(origin.read_text())
            taken.append({"title": o["title"], "changed_symbols": o["changed_symbols"]})
    return taken


def _adopt(
    adapter,
    cfg: Config,
    dirs: Dirs,
    slot: Slot,
    rec,
    used: dict[str, str],
    previous: str | None,
):
    """Turn a setter record into work/<id>/ and a draft Candidate (or a
    rejected one when the setter failed). `used`: id -> slot id;
    `previous`: the id this slot had before, removed if it changes."""
    cand_ws = _adopt_new(adapter, cfg, dirs, slot, rec, used)
    if previous and previous != cand_ws[1].id:
        for d in (dirs.work / previous, dirs.rejected / previous):
            if d.exists():
                shutil.rmtree(d)
    return cand_ws


def _adopt_new(adapter, cfg: Config, dirs: Dirs, slot: Slot, rec, used: dict[str, str]):
    if isinstance(rec, Reject) or not rec["ok"]:
        cid = f"{adapter.name}-{slot.id}"
        ws = Workspace(dirs.work / cid)
        if ws.root.exists():
            shutil.rmtree(ws.root)
        cand = Candidate(id=cid, slot=slot)
        if not isinstance(rec, Reject):
            cand.ledger_keys.append(rec["key"])
        gate, reason = (
            (rec.gate, rec.reason)
            if isinstance(rec, Reject)
            else ("setter", f"setter failed: {rec.get('error')}")
        )
        used[cid] = slot.id
        reject(dirs, ws, cand, gate, reason, 0)
        return ws, cand
    files = rec["output"]["files"]
    meta = json.loads(files["meta.json"])
    cid = f"{adapter.name}-{_slug(str(meta['slug']))}"
    on_disk = dirs.work / cid / "candidate.json"
    other = (
        Candidate.model_validate_json(on_disk.read_text()).slot.id
        if on_disk.exists()
        else None
    )
    if used.get(cid, slot.id) != slot.id or other not in (None, slot.id):
        cid = f"{cid}-{slot.id}"
    used[cid] = slot.id
    ws = Workspace(dirs.work / cid)
    if ws.root.exists():
        shutil.rmtree(ws.root)
    if (dirs.rejected / cid).exists():
        shutil.rmtree(dirs.rejected / cid)
    from crucible.agents.setter import install

    install(ws, files)
    test_file = next(Path(k).name for k in files if k.startswith("feature/"))
    kind = meta.get("change_kind")
    cand = Candidate(
        id=cid,
        slot=slot,
        title=str(meta.get("title", "")),
        summary=str(meta.get("summary", "")),
        category=str(meta.get("category", slot.subsystem)),
        change_kind=kind if kind in plan_stage.KINDS else slot.change_kind,
        requirements=ws.requirements(),
        changed_symbols=[str(s) for s in meta.get("changed_symbols") or []],
        novelty_probes=[str(s) for s in meta.get("novelty_probes") or []],
        expected_changes=_expected(meta.get("expected_changes")),
        feature_test_file=test_file,
        canary_nonce=canary_nonce(cfg.seed, cid),
        ledger_keys=[rec["key"]],
    )
    ws.save(cand)
    (ws.root / "slot.json").write_text(json.dumps(slot.model_dump(), indent=1) + "\n")
    (ws.root / "origin.json").write_text(
        json.dumps(
            {
                "slot": slot.id,
                "setter_key": rec["key"],
                "title": cand.title,
                "changed_symbols": cand.changed_symbols,
            },
            indent=1,
        )
        + "\n"
    )
    _say(cid, f"setter done for slot {slot.id}: {cand.title}")
    return ws, cand


def _run_setter(adapter, cfg, dirs, slot: Slot, code_map: str, taken: list[dict]):
    try:
        return _call("setter", AGENTS)(
            adapter,
            cfg,
            dirs,
            slot,
            code_map=code_map,
            taken=taken,
            label=f"{adapter.name}-{slot.id}",
        )
    except LedgerMiss as e:
        return Reject("setter", f"ledger miss in replay ({e})")


def _run_pipeline(adapter, cfg, dirs, ws: Workspace, cand: Candidate) -> Candidate:
    try:
        return _Pipeline(adapter, cfg, dirs, ws, cand).run()
    except Exception:  # a crash in one candidate must not stop the others
        (ws.root / "error.txt").write_text(traceback.format_exc())
        _say(cand.id, f"crashed; left as draft, see {ws.root / 'error.txt'}")
        return cand


def forge(adapter, cfg: Config, dirs: Dirs, only: str | None = None) -> list[Candidate]:
    """Forge every planned slot (or only the slot or candidate `only`).
    Returns the candidates this call worked on, in plan order."""
    slots = plan_stage.load(dirs)
    existing = _existing(dirs)
    if only:
        # A comma-separated list re-forges several candidates in one process,
        # so their setters still run in the planned waves.
        wanted = {w.strip() for w in only.split(",") if w.strip()}
        targets = {
            s.id
            for s in slots
            if s.id in wanted or (s.id in existing and existing[s.id].id in wanted)
        }
        if len(targets) != len(wanted):
            raise KeyError(
                f"no slot or candidate for some of {sorted(wanted)!r} in "
                f"{dirs.work / 'plan.json'}"
            )
    else:
        targets = {
            s.id
            for s in slots
            if s.id not in existing or existing[s.id].status == "draft"
        }
    cmap = codemap.load_or_build(adapter, dirs)
    n = max(1, cfg.budgets.candidates_in_parallel)
    used = {c.id: sid for sid, c in existing.items()}
    adopted: list[tuple[Workspace, Candidate]] = []
    with ThreadPoolExecutor(max_workers=n) as pool:
        for start in range(0, len(slots), n):
            wave = [s for s in slots[start : start + n] if s.id in targets]
            if not wave:
                continue
            taken = _taken(dirs, existing, [s.id for s in slots[:start]])
            recs = list(
                pool.map(
                    lambda s, t=taken: _run_setter(
                        adapter, cfg, dirs, s, cmap.to_prompt(s.subsystem), t
                    ),
                    wave,
                )
            )
            for s, rec in zip(wave, recs, strict=True):
                prev = existing[s.id].id if s.id in existing else None
                ws, cand = _adopt(adapter, cfg, dirs, s, rec, used, prev)
                existing[s.id] = cand
                adopted.append((ws, cand))
        drafts = [(ws, c) for ws, c in adopted if c.status == "draft"]
        done = dict(
            zip(
                [c.id for _, c in drafts],
                pool.map(lambda wc: _run_pipeline(adapter, cfg, dirs, *wc), drafts),
                strict=True,
            )
        )
    return [done.get(c.id, c) for _, c in adopted]


def close(adapter, cfg: Config, dirs: Dirs, only: str | None = None) -> list[Candidate]:
    """Run the closing round on finished candidates that forged before it
    existed (shipped, or rejected after the last round). Same calls, in the
    same order, as the closing round inside forge, so a replay hits the
    ledger for them."""
    existing = _existing(dirs)
    wanted = {w.strip() for w in (only or "").split(",") if w.strip()}
    todo = [
        c
        for c in existing.values()
        if c.status != "draft" and (not wanted or c.id in wanted or c.slot.id in wanted)
    ]

    def one(cand: Candidate) -> Candidate:
        ws = Workspace(dirs.work / cand.id)
        pipe = _Pipeline(adapter, cfg, dirs, ws, cand)
        pipe.round = cfg.budgets.repair_rounds
        try:
            pipe.close()
            pipe.finish()
            if (dirs.rejected / cand.id).exists():
                shutil.rmtree(dirs.rejected / cand.id)
        except Reject as e:
            reject(dirs, ws, cand, e.gate, e.reason, pipe.round)
        except Exception:  # one candidate's crash must not stop the others
            (ws.root / "error.txt").write_text(traceback.format_exc())
            _say(cand.id, f"closing round crashed; see {ws.root / 'error.txt'}")
        return cand

    with ThreadPoolExecutor(
        max_workers=max(1, cfg.budgets.candidates_in_parallel)
    ) as pool:
        return list(pool.map(one, todo))
