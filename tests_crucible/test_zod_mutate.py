"""zod mutation operators and the tokenizer they stand on. No Docker; the
TypeScript-parser check of the mutants is in test_zod_verifier.py."""

from __future__ import annotations

import subprocess
from collections import Counter

import pytest

from crucible.adapters import get_adapter
from crucible.adapters.zod_lang import code_tokens, tokenize
from crucible.adapters.zod_mutate import edits, mutants_for_patch
from crucible.config import ROOT

ZOD = get_adapter("zod")
EXAMPLE = ROOT / "examples" / "tasks" / "zod-max-decimals"


def _ts_files() -> list[str]:
    out = subprocess.run(
        [
            "git",
            "-C",
            str(ZOD.clone),
            "ls-tree",
            "-r",
            "--name-only",
            ZOD.base_commit,
            "packages/zod/src",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return [f for f in out if f.endswith(".ts")]


def _show(path: str) -> str:
    return subprocess.run(
        ["git", "-C", str(ZOD.clone), "show", f"{ZOD.base_commit}:{path}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def test_tokenizer_is_lossless_and_balanced_on_every_zod_file():
    files = _ts_files()
    assert len(files) > 300
    pairs = {")": "(", "]": "[", "}": "{"}
    for f in files:
        src = _show(f)
        assert "".join(t.text for t in tokenize(src)) == src, f
        depth = Counter()
        for t in code_tokens(src):
            if t.kind == "punct" and t.text in "([{":
                depth[t.text] += 1
            elif t.kind == "punct" and t.text in pairs:
                depth[pairs[t.text]] -= 1
        assert not +depth and not -depth, f


def test_tokenizer_kinds():
    src = "const r = /a\\/[/]b/g.test(x) / 2; const t = `a${f(`n${1}`)}b`; // c\n"
    kinds = [(t.kind, t.text) for t in code_tokens(src)]
    assert ("regex", "/a\\/[/]b/g") in kinds and ("punct", "/") in kinds
    assert ("template", "`a${f(`n${1}`)}b`") in kinds
    assert [t.kind for t in tokenize(src)][-2:] == ["comment", "ws"]
    assert ("punct", "?.") not in [(t.kind, t.text) for t in code_tokens("a ?.5 : b")]


SAMPLE = """export function f(a: number, b: Array<number>): boolean {
  if (a < b.length && a >= 0) {
    total += a * 2;
    log(a);
    return !done;
  }
  const t = { ok: true } as Record<string, boolean>;
  return a === 1 || false;
}
type T = { n: 1; flag: true };
interface I { x: boolean; y: 2 }
"""


def _ops(src: str, lines: set[int]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for a, b, new, op, _ in edits(src, lines):
        out.setdefault(op, []).append(f"{src[a:b]}->{new}")
    return out


def test_each_operator_on_a_sample():
    ops = _ops(SAMPLE, set(range(1, 12)))
    assert ops["flip-compare"] == ["<-><=", ">=->>", "===->!=="]
    assert ops["and-or"] == ["&&->||", "||->&&"]
    assert ops["arith"] == ["+=->-=", "*->/"]
    assert ops["drop-not"] == ["!->"]
    assert ops["flip-bool"] == ["true->false", "false->true"]
    assert ops["const+1"] == ["0->1", "2->3", "1->2"] and ops["const-1"] == [
        "2->1",
        "1->0",
    ]
    assert ops["negate-if"] == ["a < b.length && a >= 0->!(a < b.length && a >= 0)"]
    assert ops["return-undefined"] == [
        "!done->undefined",
        "a === 1 || false->undefined",
    ]
    assert ops["delete-statement"] == ["total += a * 2;->;", "log(a);->;"]


def test_types_and_generics_are_not_mutated():
    ops = _ops(SAMPLE, {1, 7, 10, 11})
    assert "flip-compare" not in ops  # `Array<number>` is a generic, not a comparison
    # the `true` of the object literal mutates; the one after `as` and the
    # literal types in `type T` and `interface I` do not
    assert ops == {"flip-bool": ["true->false"]}


def test_only_the_given_lines_are_mutated():
    assert _ops(SAMPLE, {4}) == {"delete-statement": ["log(a);->;"]}
    assert _ops(SAMPLE, set()) == {}


def test_import_lines_and_continuations_are_left_alone():
    src = 'import type * as core from "./core";\nexport * from "./x";\nconst v =\n  g(1);\n'
    assert _ops(src, {1, 2, 4}) == {"const+1": ["1->2"], "const-1": ["1->0"]}


@pytest.fixture(scope="module")
def patched(tmp_path_factory):
    co = ZOD.checkout(tmp_path_factory.mktemp("zod") / "co")
    patch = (EXAMPLE / "solution" / "solution.patch").read_text()
    subprocess.run(["git", "apply", "-"], cwd=co, input=patch, text=True, check=True)
    return co, patch


def test_mutants_of_the_worked_example(patched, tmp_path):
    co, patch = patched
    ms = list(ZOD.mutate(co, patch, 60, 7))
    assert 10 <= len(ms) <= 60
    assert {m.operator for m in ms} >= {
        "flip-compare",
        "arith",
        "const+1",
        "negate-if",
        "return-undefined",
    }
    assert all(m.file == "packages/zod/src/v4/classic/schemas.ts" for m in ms)
    assert len({m.patch for m in ms}) == len(ms) and patch not in {m.patch for m in ms}
    # every mutant is the reference plus one change, as a diff from the baseline
    for m in ms[:5]:
        base = ZOD.checkout(tmp_path / m.id)
        subprocess.run(
            ["git", "apply", "--check", "-"],
            cwd=base,
            input=m.patch,
            text=True,
            check=True,
        )
        assert m.patch.count("\n+") - patch.count("\n+") in (0, -1, 1)


def test_mutants_are_deterministic_and_capped(patched):
    co, patch = patched
    a = [(m.id, m.patch) for m in mutants_for_patch(co, patch, 8, 3, ZOD.source_dirs)]
    b = [(m.id, m.patch) for m in mutants_for_patch(co, patch, 8, 3, ZOD.source_dirs)]
    c = [(m.id, m.patch) for m in mutants_for_patch(co, patch, 8, 4, ZOD.source_dirs)]
    assert a == b and len(a) == 8 and a != c


def test_test_files_in_a_patch_are_not_mutated(patched):
    co, patch = patched
    test_file = f"{ZOD.test_dir}/x.test.ts"
    (co / test_file).write_text("const n = 1 + 2;\n")
    extra = f"diff --git a/{test_file} b/{test_file}\nnew file mode 100644\n--- /dev/null\n+++ b/{test_file}\n@@ -0,0 +1 @@\n+const n = 1 + 2;\n"
    files = {
        m.file for m in mutants_for_patch(co, patch + extra, 200, 1, ZOD.source_dirs)
    }
    assert files == {"packages/zod/src/v4/classic/schemas.ts"}
