"""Parse a pytest JUnit XML report into {test_id: status}.

Stand-in for the organiser-supplied parser.py. If the official hackathon
guide ships its own parser.py, use that file unchanged instead.

Test id format (used for fail_to_pass.json, pass_to_pass.json, canary.json):

    "<junit classname>::<junit name>"
    e.g. "tests.test_basic::test_basic_functionality"
         "tests.test_options::test_prefixes[-h]"

The ids only have to be self-consistent: the lists are produced by this same
parser, so no mapping back to pytest node ids is needed.

Standard library only. This file must never import the project under test.
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET

PASSED = "passed"
FAILED = "failed"
ERROR = "error"
SKIPPED = "skipped"


def parse_junit(path: str) -> dict[str, str]:
    """Return {test_id: status}. Raises on a missing or malformed report."""
    root = ET.parse(path).getroot()
    results: dict[str, str] = {}

    for case in root.iter("testcase"):
        test_id = f"{case.get('classname', '')}::{case.get('name', '')}"
        children = {child.tag for child in case}

        if "failure" in children:
            status = FAILED
        elif "error" in children:
            status = ERROR
        elif "skipped" in children:
            status = SKIPPED
        else:
            status = PASSED

        # A test id reported twice (setup error + call failure, reruns)
        # keeps its worst status.
        previous = results.get(test_id)

        if previous is None or _rank(status) > _rank(previous):
            results[test_id] = status

    return results


def _rank(status: str) -> int:
    return {PASSED: 0, SKIPPED: 1, FAILED: 2, ERROR: 3}[status]


if __name__ == "__main__":
    import json

    json.dump(parse_junit(sys.argv[1]), sys.stdout, indent=1, sort_keys=True)
