"""TypeScript and vitest knowledge the gates need for zod, read as text.

The pipeline never runs TypeScript on the host, so everything here works on
source text: a small lossless tokenizer (strings, template literals, regular
expressions and comments are single tokens), and the hook functions the zod
adapter wraps.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from crucible.gates._scoring import git_grep, parse_patch

SRC = "packages/zod/src"
# Paths under SRC that are tests, test helpers or snapshots, not source an
# agent may change. templates/zod/tests/test.sh restores exactly these (a test
# compares the two lists).
TEST_GLOBS = (
    f"{SRC}/**/*.test.*",
    f"{SRC}/**/*.spec.*",
    f"{SRC}/**/tests/**",
    f"{SRC}/**/__tests__/**",
    f"{SRC}/**/__snapshots__/**",
)
# Graded tests no list names. The rule, fixed before any task and applied to
# the whole graded scope at the pin: leave out a test whose pass or fail
# depends on elapsed time, because it asserts on a performance.now() or
# Date.now() difference or its check runs on a time budget. Such a test flips
# with the machine's load and no code change, so G2, G3 and P0 would read the
# load as a regression, and `make replay` could take another path on a
# quieter machine. The tests still run in the verifier; parse_results drops
# them, so the baseline, the lists, the digests and the grade never see them.
# tests_crucible/test_zod_adapter.py greps the pin for ELAPSED_TIME_CALLS and
# fails on any test it finds that is missing here. The cost: the ReDoS guard
# no longer grades new regexes (docs/adapters/zod.md, decision 10).
ELAPSED_TIME_CALLS = r"performance\.now\(|Date\.now\(|process\.hrtime|attackTimeout"
ELAPSED_TIME_TESTS: dict[str, str] = {
    f"{SRC}/v3/tests/string.test.ts::emoji validations": (
        "asserts performance.now() - start < 100 ms"
    ),
    f"{SRC}/v4/classic/tests/redos.test.ts::emoji rejects a backtracking payload in linear time": (
        "asserts the best of three performance.now() differences < 500 ms"
    ),
    f"{SRC}/v4/classic/tests/redos.test.ts::no built-in pattern is ReDoS-vulnerable": (
        "recheck's fuzz checker calls a pattern vulnerable when an attack"
        " string outruns its attackTimeout"
    ),
    f"{SRC}/v4/classic/tests/to-json-schema.test.ts::large registry converts in linear time": (
        "compares two performance.now() differences"
    ),
    f"{SRC}/v4/classic/tests/to-json-schema.test.ts::a registry of records with numeric keys converts in linear time": (
        "compares two performance.now() differences"
    ),
    f"{SRC}/v4/core/tests/compile-differential.test.ts::assert mode agrees with the parser and the runtime across generated schemas": (
        "seeded, so its verdicts are fixed, but it runs on vitest's 5 s test"
        " timeout with about 1 s of work at 2 free CPUs: under load the"
        " timeout fails it"
    ),
}
# The project's own module specifiers: an import of these is not third-party.
PACKAGE = "zod"
# Namespaces zod re-exports (`export * as core from ...`): `z.core.X` uses X.
NAMESPACES = frozenset(
    {"core", "locales", "iso", "coerce", "util", "regexes", "JSONSchema"}
)

# Network, process and file-system calls a reference patch or a hidden test
# must not contain (scope gate); the gate adds the secret words. zod compiles
# parsers with `new Function` itself, so dynamic code is not on the list.
_NODE_IO = "child_process|net|http|https|http2|dgram|dns|tls|fs|fs/promises|os|worker_threads|vm|cluster|inspector"
FORBIDDEN_CALLS = (
    r"\b(XMLHttpRequest|WebSocket|EventSource|Deno|Bun)\b"
    r"|\bfetch\s*\("
    r"|\bprocess\.(env|exit|kill|binding|dlopen)\b"
    rf"""|\b(require|import)\s*\(\s*["'`](node:)?({_NODE_IO})["'`]"""
    rf"""|\bfrom\s+["'](node:)?({_NODE_IO})["']"""
)


# --- tokenizer ------------------------------------------------------------------


@dataclass(frozen=True)
class Token:
    kind: str  # ws comment string template regex number ident punct
    text: str
    start: int  # offset in the source string

    @property
    def end(self) -> int:
        return self.start + len(self.text)


_PUNCT = sorted(
    """>>>= ... === !== **= <<= >>= >>> &&= ||= ??= => == != <= >= && || ?? ?.
    ++ -- += -= *= /= %= &= |= ^= ** << >>""".split(),
    key=len,
    reverse=True,
)
# After these a `/` starts a regular expression, not a division.
_REGEX_AFTER_WORDS = frozenset(
    "return typeof instanceof in of new delete void throw case do else yield await".split()
)
_IDENT = re.compile(r"#?[A-Za-z_$][\w$]*")
_NUMBER = re.compile(
    r"0[xX][\da-fA-F_]+n?|0[bB][01_]+n?|0[oO][0-7_]+n?"
    r"|(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d[\d_]*)?n?"
)
_WS = re.compile(r"\s+")


def _string_end(src: str, i: int) -> int:
    quote = src[i]
    j = i + 1
    while j < len(src):
        c = src[j]
        if c == "\\":
            j += 2
            continue
        if c == quote or c == "\n":
            return j + 1
        j += 1
    return len(src)


def _regex_end(src: str, i: int) -> int | None:
    """End of a regular expression literal starting at `src[i] == "/"`, or
    None when this `/` cannot open one (a newline comes first)."""
    j, in_class = i + 1, False
    while j < len(src):
        c = src[j]
        if c == "\n":
            return None
        if c == "\\":
            j += 2
            continue
        if c == "[":
            in_class = True
        elif c == "]":
            in_class = False
        elif c == "/" and not in_class:
            j += 1
            while j < len(src) and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            return j
        j += 1
    return None


def _template_end(src: str, i: int) -> int:
    """End of a template literal starting at the backtick `src[i]`; `${...}`
    parts are scanned as code, so nested strings and templates are skipped."""
    j = i + 1
    while j < len(src):
        c = src[j]
        if c == "\\":
            j += 2
            continue
        if c == "`":
            return j + 1
        if c == "$" and src.startswith("${", j):
            j = _code_end(src, j + 2)
            continue
        j += 1
    return len(src)


def _code_end(src: str, i: int) -> int:
    """Offset just past the `}` that closes code opened at `i` (depth 1)."""
    depth = 1
    for tok in _scan(src, i):
        if tok.kind == "punct" and tok.text == "{":
            depth += 1
        elif tok.kind == "punct" and tok.text == "}":
            depth -= 1
            if depth == 0:
                return tok.end
    return len(src)


def _regex_allowed(prev: Token | None) -> bool:
    if prev is None:
        return True
    if prev.kind == "ident":
        return prev.text in _REGEX_AFTER_WORDS
    if prev.kind == "punct":
        return prev.text not in (")", "]", "++", "--")
    return prev.kind not in ("number", "string", "template", "regex")


def _scan(src: str, i: int = 0):
    prev: Token | None = None
    n = len(src)
    while i < n:
        c = src[i]
        if c.isspace():
            end = _WS.match(src, i).end()
            kind = "ws"
        elif src.startswith("//", i):
            end = src.find("\n", i)
            end = n if end < 0 else end
            kind = "comment"
        elif src.startswith("/*", i):
            end = src.find("*/", i + 2)
            end = n if end < 0 else end + 2
            kind = "comment"
        elif c in "'\"":
            end, kind = _string_end(src, i), "string"
        elif c == "`":
            end, kind = _template_end(src, i), "template"
        elif c == "/" and _regex_allowed(prev) and (r := _regex_end(src, i)):
            end, kind = r, "regex"
        elif (c.isdigit() or (c == "." and src[i + 1 : i + 2].isdigit())) and (
            m := _NUMBER.match(src, i)
        ):
            end, kind = m.end(), "number"
        elif m := _IDENT.match(src, i):
            end, kind = m.end(), "ident"
        else:
            end = i + 1
            for p in _PUNCT:
                if src.startswith(p, i):
                    end = i + len(p)
                    break
            if src[i:end] == "?." and src[end : end + 1].isdigit():
                end = i + 1  # `a ?.5 : b` is a conditional, not optional chaining
            kind = "punct"
        tok = Token(kind, src[i:end], i)
        yield tok
        if kind not in ("ws", "comment"):
            prev = tok
        i = end


def tokenize(src: str) -> list[Token]:
    """Every token of `src`; their texts concatenate back to `src`."""
    return list(_scan(src))


def code_tokens(src: str) -> list[Token]:
    return [t for t in tokenize(src) if t.kind not in ("ws", "comment")]


def _unquote(tok: Token) -> str | None:
    """The value of a plain string or a template without `${...}`."""
    if tok.kind == "string" or (tok.kind == "template" and "${" not in tok.text):
        return tok.text[1:-1]
    return None


# --- hidden tests -----------------------------------------------------------------

_TEST_FNS = {"test", "it"}
_TEST_MODIFIERS = {
    "only",
    "skip",
    "concurrent",
    "sequential",
    "fails",
    "todo",
    "skipIf",
    "runIf",
}


def test_names(source: str) -> list[str]:
    """Titles of the tests a vitest file declares: `test("name", ...)` and
    `it(...)`, with modifiers such as `.skip`; `describe` titles are not tests."""
    toks = code_tokens(source)
    out = []
    for i, t in enumerate(toks):
        if t.kind != "ident" or t.text not in _TEST_FNS:
            continue
        if i and toks[i - 1].text == ".":
            continue  # `foo.test(...)`
        j = i + 1
        while (
            j + 1 < len(toks)
            and toks[j].text == "."
            and toks[j + 1].text in _TEST_MODIFIERS
        ):
            j += 2
            if (
                j < len(toks)
                and toks[j].text == "("
                and toks[j - 1].text in ("skipIf", "runIf")
            ):
                j = _skip_parens(toks, j)
        if j + 1 < len(toks) and toks[j].text == "(":
            name = _unquote(toks[j + 1])
            if name is not None:
                out.append(name)
    return out


def _skip_parens(toks: list[Token], j: int) -> int:
    depth = 0
    for k in range(j, len(toks)):
        if toks[k].text == "(":
            depth += 1
        elif toks[k].text == ")":
            depth -= 1
            if depth == 0:
                return k + 1
    return len(toks)


def tagged_for(test_id: str, requirement: str) -> bool:
    """A report id is `<file>::<describe > ... > title>`; the test or a
    describe block around it is named `test_r<N>_...`."""
    tag = f"test_{requirement.lower()}_"
    _, _, name = test_id.partition("::")
    return any(part.strip().startswith(tag) for part in name.split(" > "))


def test_in_file(test_id: str, file_name: str) -> bool:
    """vitest's JUnit classname is the test file's path from the repository root."""
    path = test_id.split("::", 1)[0]
    return path.rsplit("/", 1)[-1] == file_name


def normalize_test_id(test_id: str) -> str:
    """Map a test as vitest prints it (`src/v4/classic/tests/x.test.ts > d > t`,
    with or without a ` FAIL `/project prefix, paths from packages/zod or the
    repository root) to the report id `packages/zod/src/.../x.test.ts::d > t`.
    Report ids and anything without a test file path come back unchanged."""
    text = test_id.strip()
    if "::" in text:
        return text
    parts = [p.strip() for p in text.split(" > ")]
    m = re.search(r"(\S+\.(?:test|spec)\.[cm]?[jt]sx?)$", parts[0])
    if not m or len(parts) < 2:
        return text
    path = m.group(1).removeprefix("./")
    if not path.startswith("packages/"):
        path = f"packages/{PACKAGE}/{path}"
    return f"{path}::{' > '.join(parts[1:])}"


# --- names --------------------------------------------------------------------------

_SPEC = re.compile(r"""^(?:zod|zod/.+)$""")


def _import_specs(toks: list[Token]) -> list[tuple[int, int, str]]:
    """(first token, last token, module) of every `import ... from "m"` /
    `export ... from "m"` statement, plus `import "m"` and `import("m")`."""
    out = []
    for i, t in enumerate(toks):
        if t.kind != "ident" or t.text not in ("import", "export", "require"):
            continue
        if i and toks[i - 1].text == ".":
            continue
        j = i + 1
        if j < len(toks) and toks[j].text == "(":  # import("m") / require("m")
            if j + 1 < len(toks) and (m := _unquote(toks[j + 1])) is not None:
                out.append((i, j + 1, m))
            continue
        if t.text == "require":
            continue
        if (
            j < len(toks)
            and (m := _unquote(toks[j])) is not None
            and t.text == "import"
        ):
            out.append((i, j, m))  # import "m"
            continue
        depth = 0
        for k in range(j, min(len(toks), j + 400)):
            x = toks[k].text
            if x in "{([":
                depth += 1
            elif x in "})]":
                depth -= 1
            elif x == ";" and depth <= 0:
                break
            elif x == "from" and depth == 0 and k + 1 < len(toks):
                if (m := _unquote(toks[k + 1])) is not None:
                    out.append((i, k + 1, m))
                break
    return out


def foreign_imports(line: str) -> list[str]:
    """Modules one added source line imports that are not zod itself and not
    relative: zod has no runtime dependencies and runs outside Node, so a
    Node built-in counts as foreign too."""
    out = []
    for _, _, mod in _import_specs(code_tokens(line)):
        if mod.startswith(".") or _SPEC.match(mod):
            continue
        out.append(mod)
    return out


def names_used(source: str, submodules: frozenset[str]) -> set[str]:
    """Public zod names a test file uses: `z.X` (through namespaces such as
    `z.core.X`) for every alias bound to a zod module, and named imports from
    one. Strings and comments are not code."""
    toks = code_tokens(source)
    aliases: set[str] = set()
    names: set[str] = set()
    for first, last, mod in _import_specs(toks):
        if not _SPEC.match(mod) or toks[first].text != "import":
            continue
        clause = toks[first + 1 : last - 1]  # between `import` and `from`
        k = 0
        while k < len(clause):
            x = clause[k].text
            if x == "*" and k + 2 < len(clause) and clause[k + 1].text == "as":
                aliases.add(clause[k + 2].text)
                k += 3
            elif x == "{":
                end = next(
                    (m for m in range(k, len(clause)) if clause[m].text == "}"),
                    len(clause),
                )
                inner = clause[k + 1 : end]
                for item in _split_commas(inner):
                    words = [w.text for w in item if w.text != "type"]
                    if not words:
                        continue
                    names.add(words[0])
                    if words[0] == "z":  # `import { z } from "zod"` binds the namespace
                        aliases.add(words[-1])
                k = end + 1
            elif (
                clause[k].kind == "ident"
                and x != "type"
                and (k == 0 or clause[k - 1].text in (",", "type"))
            ):
                aliases.add(x)  # default import: the namespace
                k += 1
            else:
                k += 1
    for i, t in enumerate(toks[:-2]):
        if t.kind != "ident" or t.text not in aliases or toks[i + 1].text != ".":
            continue
        if i and toks[i - 1].text in (".", "?."):
            continue
        name = toks[i + 2].text
        if name in submodules and i + 4 < len(toks) and toks[i + 3].text == ".":
            name = toks[i + 4].text
        names.add(name)
    return {
        n
        for n in names
        if _IDENT.fullmatch(n) and not n.startswith(("_", "#")) and n != "z"
    }


def _split_commas(toks: list[Token]) -> list[list[Token]]:
    out: list[list[Token]] = [[]]
    for t in toks:
        if t.text == ",":
            out.append([])
        else:
            out[-1].append(t)
    return [c for c in out if c]


# Definitions, as POSIX EREs for `git grep -o`: declarations, `export { a as b }`
# aliases, members of interfaces and classes, and methods zod attaches to
# schema instances (`inst.email = ...`).
_DECL = (
    r"^[[:space:]]*(export[[:space:]]+)?(default[[:space:]]+)?(declare[[:space:]]+)?"
    r"(abstract[[:space:]]+)?(async[[:space:]]+)?"
    r"(function\*?|class|const|let|var|type|interface|enum|namespace)[[:space:]]+[A-Za-z_$][A-Za-z0-9_$]*"
)
_ALIAS = r"[A-Za-z_$][A-Za-z0-9_$]*[[:space:]]+as[[:space:]]+[A-Za-z_$][A-Za-z0-9_$]*[[:space:]]*[,}]"
_MEMBER = r"^[[:space:]]+(readonly[[:space:]]+)?[A-Za-z_$][A-Za-z0-9_$]*\??(<[^>]*>)?\("
_INST = r"inst\.[A-Za-z_$][A-Za-z0-9_$]*[[:space:]]*="


def defined_names(adapter, ref: str) -> set[str]:
    names: set[str] = set()
    specs = adapter.source_pathspecs()
    for text in git_grep(adapter, ref, _DECL, specs, only=True):
        names.add(text.split()[-1])
    for text in git_grep(adapter, ref, _ALIAS, specs, only=True):
        names.add(re.split(r"\s+", text.rstrip(",} \t"))[-1])
    for text in git_grep(adapter, ref, _MEMBER, specs, only=True):
        names.add(
            re.sub(r"^\s*(readonly\s+)?", "", text)
            .split("?")[0]
            .split("<")[0]
            .split("(")[0]
        )
    for text in git_grep(adapter, ref, _INST, specs, only=True):
        names.add(text.split(".", 1)[1].split("=")[0].strip())
    return {n for n in names if _IDENT.fullmatch(n)}


_PRIVATE = (
    re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\*?\s+(_[\w$]+)"),
    re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+(_[\w$]+)"),
    re.compile(
        r"^\s*(?:private|protected)\s+(?:readonly\s+)?(?:static\s+)?([A-Za-z_$][\w$]*)"
    ),
    re.compile(r"^\s*(?:static\s+)?(#[A-Za-z_$][\w$]*)\s*[=:;(]"),
    re.compile(r"\b(?:this|inst)\.(_[\w$]+)\s*=(?!=)"),
)


def private_names(line: str) -> list[str]:
    """Internal names one added line defines: `_name` functions, variables
    and instance fields, `private`/`protected` members, `#fields`. zod's own
    `_zod` bag is a public convention, not a new private name."""
    return [
        m.group(1)
        for rx in _PRIVATE
        if (m := rx.search(line)) and m.group(1) not in ("_zod", "_def")
    ]


_TOP = re.compile(
    r"^(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?"
    r"(?:function\*?|class|const|let|var|type|interface|enum|namespace)\s+([A-Za-z_$][\w$]*)"
)


def changed_symbols(patch: str) -> set[str]:
    """`file::name` of the top-level declarations a patch adds lines to. A line
    belongs to the declaration git names in the hunk header, or to the last
    declaration that starts in column 0 above it; a closing bracket in column
    0 ends it, and any other column-0 statement (an import, an export list)
    belongs to no symbol."""
    out: set[str] = set()
    for f in parse_patch(patch):
        for h in f.hunks:
            m = _TOP.match(h.context)
            current = m.group(1) if m else None
            for kind, _, text in h.lines:
                closing = False
                if text[:1].strip():
                    if m := _TOP.match(text):
                        current = m.group(1)
                    elif text[0] in "}])":
                        closing = True
                    else:
                        current = None
                if kind == "+" and current and text.strip():
                    out.add(f"{f.path}::{current}")
                if closing:
                    current = None
    return out


def _ere_escape(text: str) -> str:
    return re.sub(r"([.\[\](){}*+?|^$\\])", r"\\\1", text)


def novelty_probes(names: list[str]) -> list[str]:
    """One ERE per new name: a key with a quoted value (`format: "isbn"`)
    is searched as that key and value, since the key alone is common; any
    other option key (`unique: true`, `unique=`) as a key, `Class.method` as
    `.method`, an identifier as a word, anything else as literal text."""
    ident = r"[A-Za-z_$][A-Za-z0-9_$]*"
    probes = []
    for raw in names:
        n = raw.strip()
        if not n:
            continue
        if m := re.fullmatch(rf"({ident})\s*[:=]\s*([\"'`])(.+)\2", n):
            key, value = m.group(1), m.group(3)
            quote = "[\"'`]"
            probes.append(
                rf"\b{_ere_escape(key)}[[:space:]]*[?]?[[:space:]]*[:=][[:space:]]*"
                + quote
                + _ere_escape(value)
                + quote
            )
        elif re.fullmatch(rf"{ident}\s*[:=].*", n):
            key = re.split(r"[:=]", n, maxsplit=1)[0].strip()
            probes.append(rf"\b{_ere_escape(key)}[[:space:]]*[?]?[[:space:]]*:")
        elif re.fullmatch(rf"{ident}(\.{ident})+(\(\))?", n):
            member = n.removesuffix("()").split(".")[-1]
            probes.append(rf"\.{_ere_escape(member)}\b")
        elif re.fullmatch(rf"{ident}(\(\))?", n):
            n = n.removesuffix("()")
            if len(n) < 4:
                continue  # too short to search without false hits
            probes.append(rf"\b{_ere_escape(n)}\b")
        else:
            probes.append(_ere_escape(n))
    return probes
