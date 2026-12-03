"""File layout of one candidate under work/<id>/.

Every stage and gate reads and writes a candidate through this class, so
the layout is defined once:

  work/<id>/
    candidate.json            Candidate model (status, gates, repairs)
    slot.json                 the planner's slot
    setter/                   the setter's raw outputs (from the ledger)
      requirements.json  instruction.md  meta.json  solution.patch
      feature/<test file>
    tests/                    assembled verifier dir (test.sh, grade.py,
                              parser.py, feature tests, canary, lists)
    attacks/
      ablation/   *.patch + manifest.json   (one per requirement)
      breaker/    *.patch + manifest.json   (breaker agent)
      mutants/    *.patch + manifest.json   (adapter mutation operators)
      tamper/     *.patch                   (fixed probes, via the adapter)
      solver/     *.patch + meta.json       (blind second solutions)
    judge.json                judge agent output
    gates/<gate-key>.json     full details per gate (scenario rows etc.)
    repairs.log               one line per repair round
"""

from __future__ import annotations

import json
from pathlib import Path

from crucible.models import Candidate, Requirement


class Workspace:
    def __init__(self, root: Path) -> None:
        self.root = root

    # setter outputs
    @property
    def setter(self) -> Path:
        return self.root / "setter"

    @property
    def instruction(self) -> Path:
        return self.setter / "instruction.md"

    @property
    def requirements_file(self) -> Path:
        return self.setter / "requirements.json"

    @property
    def meta_file(self) -> Path:
        return self.setter / "meta.json"

    @property
    def solution(self) -> Path:
        return self.setter / "solution.patch"

    @property
    def feature_dir(self) -> Path:
        return self.setter / "feature"

    # assembled verifier dir and attacks
    @property
    def tests(self) -> Path:
        return self.root / "tests"

    def attacks(self, kind: str) -> Path:
        """kind: ablation | breaker | mutants | tamper | solver"""
        return self.root / "attacks" / kind

    @property
    def judge_file(self) -> Path:
        return self.root / "judge.json"

    def gate_file(self, key: str) -> Path:
        return self.root / "gates" / f"{key}.json"

    @property
    def candidate_file(self) -> Path:
        return self.root / "candidate.json"

    @property
    def repairs_log(self) -> Path:
        return self.root / "repairs.log"

    # convenience readers
    def load(self) -> Candidate:
        return Candidate.model_validate_json(self.candidate_file.read_text())

    def save(self, cand: Candidate) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.candidate_file.write_text(cand.model_dump_json(indent=1) + "\n")

    def requirements(self) -> list[Requirement]:
        return [
            Requirement(**r) for r in json.loads(self.requirements_file.read_text())
        ]

    def feature_tests(self) -> dict[str, str]:
        """{file name: source} of the hidden test files: every file in
        feature/ (the pipeline writes nothing else there), in any language."""
        return {
            p.name: p.read_text()
            for p in sorted(self.feature_dir.glob("*"))
            if p.is_file() and not p.name.startswith(".")
        }

    def write_gate_details(self, key: str, data: object) -> str:
        path = self.gate_file(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=1, default=str) + "\n")
        return str(path)
