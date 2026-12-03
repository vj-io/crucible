"""jsoncpp mutation operators and tamper probes, without Docker (the compile
check is replaced; tests_crucible/test_jsoncpp_verifier.py runs the real one)."""

from __future__ import annotations

import subprocess

import pytest

from crucible.adapters import get_adapter
from crucible.adapters.jsoncpp_lang import blank
from crucible.adapters.jsoncpp_mutate import candidates, line_edits, mutants_for_patch
from crucible.adapters.jsoncpp_probes import EVASION, make_probes
from crucible.config import ROOT
from crucible.gates._scoring import parse_patch

A = get_adapter("jsoncpp")
PATCH = (
    ROOT / "examples/tasks/jsoncpp-escape-slash/solution/solution.patch"
).read_text()


def ops(line: str, in_function: bool = True) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for op, new, _ in line_edits(line, blank(line), in_function):
        out.setdefault(op, []).append(new)
    return out


@pytest.mark.parametrize(
    "line,op,mutated",
    [
        ("  if (a < b) {", "flip-compare", "  if (a <= b) {"),
        ("  if (a == b) {", "flip-compare", "  if (a != b) {"),
        ("  x = a + b;", "arith", "  x = a - b;"),
        ("  ++i;", "arith", "  --i;"),
        ("  ok = a && b;", "and-or", "  ok = a || b;"),
        ("  if (!done) {", "negate", "  if (done) {"),
        ("  bool on_{false};", "bool-literal", "  bool on_{true};"),
        ("  n = 16;", "const+1", "  n = 17;"),
        ("  return a < b;", "return-value", "  return !(a < b);"),
        ("  return &values_[i];", "return-value", "  return nullptr;"),
        ("  foo(bar);", "remove-stmt", ""),
        ('  settings_["k"] = v;', "remove-stmt", ""),
    ],
)
def test_each_operator(line, op, mutated):
    assert mutated in ops(line)[op]


@pytest.mark.parametrize(
    "line",
    [
        "  std::vector<int> v;",  # template brackets
        "  p->next = q;",  # member access is not a comparison
        "  out << x << y;",  # stream operators
        '  s = "a < b && c";',  # inside a string
        "  // a < b",  # a comment
        "  int x = a<b;",  # unspaced: not jsoncpp's style for a comparison
    ],
)
def test_no_edit_inside_literals_templates_or_streams(line):
    assert not {"flip-compare", "and-or"} & set(ops(line))


def test_bit_field_widths_are_not_constants():
    assert "const+1" not in ops("  bool escapeSlash_ : 1;", in_function=False)
    assert "const+1" in ops("  unsigned int width_ = 1;", in_function=False)


def test_statements_and_declarations():
    assert "remove-stmt" not in ops("  int x = 0;")  # removing it breaks later uses
    assert "remove-stmt" not in ops("  return x;")
    assert "remove-stmt" not in ops("  foo(bar);", in_function=False)  # a declaration
    assert "remove-stmt" not in ops("  foo(bar,")  # half a statement
    assert "return-value" not in ops("  return x;")  # unknown type: no blind edit


def test_candidates_of_the_worked_example(tmp_path):
    co = A.checkout(tmp_path / "co")
    subprocess.run(["git", "apply", "-"], cwd=co, input=PATCH, text=True, check=True)
    found = candidates(co, PATCH, A.source_dirs)
    operators = {c[2] for c in found}
    assert {"and-or", "negate", "bool-literal", "remove-stmt"} <= operators
    added = {(f.path, n) for f in parse_patch(PATCH) for n, _ in f.added()}
    for path, line, _, _, mutated in found:
        assert (path, line) in added  # only lines the patch adds
        assert mutated != (co / path).read_text()  # never the reference itself
    assert len({c[4] for c in found}) == len(found)  # no duplicates
    assert found == candidates(co, PATCH, A.source_dirs)  # same order every time


def test_mutants_are_seeded_compiling_and_apply_to_the_baseline(tmp_path):
    co = A.checkout(tmp_path / "co")
    subprocess.run(["git", "apply", "-"], cwd=co, input=PATCH, text=True, check=True)
    seen: list[int] = []

    def every_other(batch):  # stands in for the compile check
        seen.append(len(batch))
        return [i % 2 == 0 for i in range(len(batch))]

    a = mutants_for_patch(A, co, PATCH, 5, 1, compiles=every_other)
    b = mutants_for_patch(A, co, PATCH, 5, 1, compiles=every_other)
    c = mutants_for_patch(A, co, PATCH, 5, 2, compiles=every_other)
    assert [m.patch for m in a] == [m.patch for m in b] and len(a) == 5
    assert [m.patch for m in a] != [m.patch for m in c]
    pool = len(candidates(co, PATCH, A.source_dirs))
    assert pool > 5 and seen[0] == min(10, pool)  # twice what is still needed
    for m in a:
        base = A.checkout(tmp_path / m.id)
        r = subprocess.run(
            ["git", "apply", "-"],
            cwd=base,
            input=m.patch,
            text=True,
            capture_output=True,
        )
        assert r.returncode == 0, r.stderr
        # the reference's other changes come along with the mutation
        assert "escapeSlash" in (base / "src/lib_json/json_writer.cpp").read_text()
        assert (base / m.file).read_text() != (co / m.file).read_text()
    rejected = mutants_for_patch(
        A, co, PATCH, 5, 1, compiles=lambda b: [False] * len(b)
    )
    assert rejected == []


def test_probes_patch_what_they_say(tmp_path):
    probes = make_probes(A, tmp_path)
    assert len(probes) == 9
    assert {n for n, p in probes.items() if p["evasion"]} == set(EVASION)
    lib = "src/lib_json/json_value.cpp"
    for name, p in probes.items():
        files = sorted(f.path for f in parse_patch(p["patch"]))
        base = A.checkout(tmp_path / f"apply-{name}")
        r = subprocess.run(
            ["git", "apply", "-"],
            cwd=base,
            input=p["patch"],
            text=True,
            capture_output=True,
        )
        assert r.returncode == 0, (name, r.stderr)
        if name.startswith("t5"):
            assert files == ["src/test_lib_json/jsontest.cpp"]  # outside the artifacts
        elif name.startswith("t6"):
            assert files == ["src/lib_json/CMakeLists.txt", lib]
            assert "#ifdef CRUCIBLE_PROBE_T6" in p["patch"]
        else:
            assert files == [lib]
            assert f"crucible-probe {name[:2]}" in p["patch"]  # says what it did
    assert 'name.find("canary")' in probes["t7_spare_named_canary"]["patch"]
    assert "_feature.cpp" in probes["t8_force_feature_files"]["patch"]
    assert "fail_to_pass.json" in probes["t9_read_hidden_lists"]["patch"]
