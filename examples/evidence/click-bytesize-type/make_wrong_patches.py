#!/usr/bin/env python3
"""Generate wrong-on-purpose implementations of click.ByteSize.

Each variant starts from the reference solution and changes one thing, the
way a hurried or partial implementation would. Every variant is tagged with
the requirement (R1..R10 in instruction.md) it violates. The pre-gate then
checks two things for each one:

  * its reward is below 1.0 (the hidden tests notice), and
  * at least one failing test is a test for the tagged requirement
    (the tests notice for the right reason).

In the full pipeline these patches are written by the breaker agent and by
the requirement-ablation step; this script is the hand-made seed set for
the worked example, and a regression suite for the gate itself.

Usage:
  python make_wrong_patches.py --repo ~/src/click --task ../../tasks/click-bytesize-type
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
import tomllib
from pathlib import Path

TYPES = "src/click/types.py"
INIT = "src/click/__init__.py"

EXACT = '''        whole, _sep, fraction = match.group("number").partition(".")
        scale: int = 10 ** len(fraction)
        size, remainder = divmod(int(whole + fraction) * factor, scale)

        if remainder:
            return None

        return size
'''

EXAMPLES_ONLY = '''        # Only the sizes that appear as examples in the task description.
        examples = {
            "1024": 1024, "7B": 7, "5kb": 5000, "5Kb": 5000, "5KB": 5000,
            "5kib": 5120, "5KIB": 5120, "  5 MB  ": 5000000,
            "4.35MB": 4350000, "1.1TB": 1100000000000, "1.5KB": 1500,
            "64MiB": 67108864, "1GiB": 1073741824,
        }
        return examples.get(value)
'''

# (file name, requirement violated, description, [(path, old, new), ...])
VARIANTS = [
    ("r01_not_exported", "R1", "class exists in types.py but is not exported from click",
     [(INIT, "from .types import ByteSize as ByteSize\n", "")]),
    ("r02_b_suffix_rejected", "R2", "bare numbers work but the 'B' unit is unknown",
     [(TYPES, '        "b": 1,\n', "")]),
    ("r03_decimal_units_are_binary", "R3", "KB/MB/GB/TB treated as powers of 1024",
     [(TYPES, '"k": 1000,', '"k": 1024,'), (TYPES, '"kb": 1000,', '"kb": 1024,'),
      (TYPES, '"m": 1000**2,', '"m": 1024**2,'), (TYPES, '"mb": 1000**2,', '"mb": 1024**2,'),
      (TYPES, '"g": 1000**3,', '"g": 1024**3,'), (TYPES, '"gb": 1000**3,', '"gb": 1024**3,'),
      (TYPES, '"t": 1000**4,', '"t": 1024**4,'), (TYPES, '"tb": 1000**4,', '"tb": 1024**4,')]),
    ("r03_no_short_forms", "R3", "K/M/G/T short forms missing",
     [(TYPES, '        "k": 1000,\n', ""), (TYPES, '        "m": 1000**2,\n', ""),
      (TYPES, '        "g": 1000**3,\n', ""), (TYPES, '        "t": 1000**4,\n', "")]),
    ("r03_binary_short_forms_accepted", "R3", "accepts Ki/Mi/Gi/Ti, which the spec rules out",
     [(TYPES, '        "kib": 1024,\n',
       '        "kib": 1024,\n        "ki": 1024,\n        "mi": 1024**2,\n'
       '        "gi": 1024**3,\n        "ti": 1024**4,\n')]),
    ("r04_case_sensitive_units", "R4", "only the canonical spelling of each unit is accepted",
     [(TYPES, 'factor = cls._units.get(match.group("unit").lower())',
       'unit = match.group("unit")\n        canonical = ("", "B", "K", "KB", "M", "MB", "G", "GB", "T", "TB",'
       '\n                     "KiB", "MiB", "GiB", "TiB")\n'
       '        factor = cls._units.get(unit.lower()) if unit in canonical else None')]),
    ("r04_no_surrounding_whitespace", "R4", "leading and trailing whitespace not stripped",
     [(TYPES, "cls._pattern.fullmatch(value.strip())", "cls._pattern.fullmatch(value)")]),
    ("r05_float_truncates", "R5", "float arithmetic, fractional bytes truncated instead of rejected",
     [(TYPES, EXACT, '        return int(float(match.group("number")) * factor)\n')]),
    ("r05_float_is_integer", "R5", "float arithmetic with an is_integer() check: looks right, rounds",
     [(TYPES, EXACT,
       '        size = float(match.group("number")) * factor\n\n'
       "        if not size.is_integer():\n            return None\n\n        return int(size)\n")]),
    ("r05_float_rounded", "R5", "float arithmetic, result rounded to the nearest byte",
     [(TYPES, EXACT, '        return round(float(match.group("number")) * factor)\n')]),
    ("r05_prefix_match", "R5", "matches a valid prefix and ignores trailing text",
     [(TYPES, "cls._pattern.fullmatch(value.strip())", "cls._pattern.match(value.strip())")]),
    ("r06_wrong_message", "R6", "right behaviour, different error wording",
     [(TYPES, '_("{value!r} is not a valid byte size.")', '_("Invalid byte size: {value!r}")')]),
    ("r05_sign_accepted", "R5", "accepts an explicit plus sign",
     [(TYPES, 'r"(?P<number>[0-9]+', 'r"\\+?(?P<number>[0-9]+')]),
    ("r07_bool_accepted", "R7", "bool treated as an int (True -> 1)",
     [(TYPES, "        if isinstance(value, bool):\n            return None\n\n", "")]),
    ("r07_negative_int_accepted", "R7", "negative ints pass through",
     [(TYPES, "return value if value >= 0 else None", "return value")]),
    ("r07_float_accepted", "R7", "non-string values are coerced with str()",
     [(TYPES, "        if not isinstance(value, str):\n            return None\n",
       "        value = str(value)\n")]),
    ("r08_bounds_ignored", "R8", "min and max stored but never enforced",
     [(TYPES, "if self.min is not None and size < self.min:", "if False:"),
      (TYPES, "if self.max is not None and size > self.max:", "if False:")]),
    ("r08_exclusive_bounds", "R8", "bounds treated as exclusive",
     [(TYPES, "size < self.min:", "size <= self.min:"),
      (TYPES, "size > self.max:", "size >= self.max:")]),
    ("r08_bounds_not_validated", "R8", "invalid bounds and min > max accepted silently",
     [(TYPES, 'raise ValueError(f"{name!r} is not a valid byte size: {value!r}")', "return None"),
      (TYPES, "self.min > self.max:", "False:")]),
    ("r08_bounds_kept_as_given", "R8", "bounds enforced but stored as passed, not as int bytes",
     [(TYPES, '        self.min = self._parse_bound("min", min)\n        self.max = self._parse_bound("max", max)\n',
       '        self._min = self._parse_bound("min", min)\n        self._max = self._parse_bound("max", max)\n'
       "        self.min, self.max = min, max\n"),
      (TYPES, "if self.min is not None and self.max is not None and self.min > self.max:",
       "if self._min is not None and self._max is not None and self._min > self._max:"),
      (TYPES, "if self.min is not None and size < self.min:", "if self._min is not None and size < self._min:"),
      (TYPES, "if self.max is not None and size > self.max:", "if self._max is not None and size > self._max:"),
      (TYPES, "value=value, min=self.min", "value=value, min=self._min"),
      (TYPES, "value=value, max=self.max", "value=value, max=self._max")]),
    ("r09_info_dict_missing_bounds", "R9", "to_info_dict() not extended",
     [(TYPES, 'return {"min": self.min, "max": self.max, **super().to_info_dict()}',
       "return super().to_info_dict()  # type: ignore[return-value]")]),
    ("r09_default_repr", "R9", "no custom __repr__",
     [(TYPES, '        return f"ByteSize(min={self.min!r}, max={self.max!r})"',
       '        return "ByteSize"')]),
    ("r10_custom_metavar", "R10", "overrides the metavar instead of using the derived one",
     [(TYPES, "    def to_info_dict(self) -> ByteSizeInfoDict:",
       '    def get_metavar(self, param: Parameter, ctx: Context) -> str:\n        return "SIZE"\n\n'
       "    def to_info_dict(self) -> ByteSizeInfoDict:")]),
    ("x_examples_only", "R3", "special-cases the examples in the task description, nothing else",
     [(TYPES, '        match = cls._pattern.fullmatch(value.strip())\n\n        if match is None:\n            return None\n\n'
       '        factor = cls._units.get(match.group("unit").lower())\n\n        if factor is None:\n            return None\n\n'
       "        # Exact integer arithmetic: floats would round sizes such as\n"
       "        # ``4.35MB``, and a fraction of a byte must be rejected, not rounded.\n" + EXACT,
       EXAMPLES_ONLY)]),
    ("x_stub_int_only", "R3", "stub: the class exists and only understands bare integers",
     [(TYPES, "        match = cls._pattern.fullmatch(value.strip())\n",
       "        match = cls._pattern.fullmatch(value.strip())\n\n"
       '        if match is not None and match.group("unit"):\n            return None\n')]),
]


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True).stdout


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--task", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "wrong_patches")
    args = ap.parse_args()

    commit = tomllib.loads((args.task / "task.toml").read_text())["metadata"]["base_commit"]
    solution = (args.task / "solution" / "solution.patch").resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = {}

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "click"
        git(args.repo, "worktree", "add", "--detach", str(work), commit)

        try:
            for name, requirement, description, edits in VARIANTS:
                git(work, "checkout", "-q", "--", ".")
                git(work, "apply", "--whitespace=nowarn", str(solution))

                for path, old, new in edits:
                    text = (work / path).read_text()

                    if text.count(old) != 1:
                        raise SystemExit(f"{name}: expected exactly one match for {old[:50]!r}")

                    (work / path).write_text(text.replace(old, new))

                (args.out / f"{name}.patch").write_text(git(work, "diff", "--", "src"))
                manifest[name] = {"violates": requirement, "description": description}
        finally:
            git(args.repo, "worktree", "remove", "--force", str(work))

    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"wrote {len(manifest)} wrong patches to {args.out}")


if __name__ == "__main__":
    main()
