"""What the planner and the setter know about jsoncpp: its subsystems, the
public names per source file, and hand-written seed ideas."""

from __future__ import annotations

import re
from pathlib import Path

from crucible.adapters.base import CodeMap, Subsystem
from crucible.adapters.jsoncpp_lang import KEYWORDS, line_scopes, mask, symbol_at

V_H, V_CPP = "include/json/value.h", "src/lib_json/json_value.cpp"
R_H, R_CPP = "include/json/reader.h", "src/lib_json/json_reader.cpp"
W_H, W_CPP = "include/json/writer.h", "src/lib_json/json_writer.cpp"

HEADER_OF = {
    V_CPP: V_H,
    "src/lib_json/json_valueiterator.inl": V_H,
    R_CPP: R_H,
    W_CPP: W_H,
    "src/lib_json/json_tool.h": W_H,
}

SUBSYSTEMS = [
    Subsystem(
        "value-model",
        "Value model",
        [V_H, V_CPP],
        "the Value type: its kinds, conversions, comparison and ordering",
    ),
    Subsystem(
        "value-access",
        "Member access and paths",
        [V_H, V_CPP, "src/lib_json/json_valueiterator.inl"],
        "finding, reading and removing members and elements, Path and iteration",
    ),
    Subsystem(
        "reader-settings",
        "Reader settings",
        [R_H, R_CPP],
        "what CharReaderBuilder settings accept or reject while parsing",
    ),
    Subsystem(
        "reader-errors",
        "Parse errors",
        [R_H, R_CPP],
        "the structured and formatted errors a reader reports",
    ),
    Subsystem(
        "writer-layout",
        "Writer layout",
        [W_H, W_CPP],
        "how StreamWriterBuilder lays out arrays, objects and indentation",
    ),
    Subsystem(
        "number-format",
        "Number formatting",
        [W_H, W_CPP, "src/lib_json/json_tool.h"],
        "how integers and doubles are written as text",
    ),
    Subsystem(
        "string-escaping",
        "Strings and escaping",
        [W_H, W_CPP, R_CPP, "src/lib_json/json_tool.h"],
        "how strings are quoted, escaped and unescaped",
    ),
    Subsystem(
        "comments",
        "Comments",
        [V_H, V_CPP, R_CPP, W_CPP],
        "how comments are kept on values, read and written",
    ),
]

# Hand-written planner seeds. Each was checked to be new: none of its names
# or behaviour exists at the pinned commit 8519b838 (1.9.8) or at upstream
# HEAD 93acc7b155048f1a66c43235cc205519f1e7a6ea (2026-10-26), searched with
# `git grep` over src/lib_json, include/json, README.md and doc/, and the 18
# commits between them are fixes, CI and docs.
SEED_IDEAS: list[dict[str, str]] = [
    {
        "name": "numeric-equality",
        "subsystem": "value-model",
        "change_kind": "behaviour-change",
        "depth": "paired",
        "text": "Values holding the same number compare equal whatever their"
        " numeric kind: `Value(1) == Value(1u) == Value(1.0)`, and `<`,"
        " `compare` and the other operators order int, uint and real values"
        " by numeric value (today the kind decides first), consistently with"
        " `==`",
    },
    {
        "name": "json-pointer",
        "subsystem": "value-access",
        "change_kind": "new-public-api",
        "depth": "paired",
        "text": "RFC 6901 JSON Pointer lookup on Value: `const Value*"
        " Value::resolvePointer(const String& pointer) const` returns the"
        " value at `/a/0/b` (with `~0` and `~1` escapes, array indices without"
        " leading zeros) or nullptr, and rejects malformed pointers; it"
        " agrees with the existing Path class on the same locations",
    },
    {
        "name": "visit",
        "subsystem": "value-access",
        "change_kind": "new-public-api",
        "depth": "isolated",
        "text": "a depth-first traversal: `Value::visit(visitor)` calls the"
        " visitor with each value's location (member names and indices)"
        " and the value, in document order, and a visitor returning false"
        " skips that value's children",
    },
    {
        "name": "allowHexNumbers",
        "subsystem": "reader-settings",
        "change_kind": "extension",
        "depth": "paired",
        "text": "a CharReaderBuilder setting `allowHexNumbers` (off by"
        " default, off in strictMode) that accepts hexadecimal integers such"
        " as `0x1F` and `-0x10` as int or uint values, rejects `0x` with no"
        " digits and hexadecimal values out of 64-bit range with an error,"
        " and is listed by validate()",
    },
    {
        "name": "error-line-column",
        "subsystem": "reader-errors",
        "change_kind": "extension",
        "depth": "cross-cutting",
        "text": "structured parse errors carry the 1-based line and column of"
        " where each error starts and ends, beside the byte offsets that"
        " exist today, for CharReader and the legacy Reader alike, and"
        " consistent with the line and column in the formatted messages",
    },
    {
        "name": "maxInlineWidth",
        "subsystem": "writer-layout",
        "change_kind": "extension",
        "depth": "paired",
        "text": "a StreamWriterBuilder setting `maxInlineWidth`: an array of"
        " scalars whose one-line form fits in that many characters is written"
        " on one line, `[ 1, 2, 3 ]`, else one element per line; the default"
        " keeps today's layout, and validate() accepts only non-negative"
        " integers",
    },
    {
        "name": "shortest-doubles",
        "subsystem": "number-format",
        "change_kind": "behaviour-change",
        "depth": "cross-cutting",
        "text": "doubles are written by default as the shortest decimal that"
        " reads back to the same double (0.1 as `0.1`, not"
        " `0.10000000000000001`) by StreamWriterBuilder, toStyledString and"
        " asString; an explicit `precision` setting keeps today's fixed"
        " number of significant digits",
    },
    {
        "name": "parseQuotedString",
        "subsystem": "string-escaping",
        "change_kind": "new-public-api",
        "depth": "paired",
        "text": "a public `bool Json::parseQuotedString(const String& literal,"
        " String& decoded)` that decodes one JSON string literal (quotes,"
        " every escape, surrogate pairs) and returns false for an invalid one;"
        " it is the inverse of valueToQuotedString for every string",
    },
    {
        "name": "clearComments",
        "subsystem": "comments",
        "change_kind": "new-public-api",
        "depth": "isolated",
        "text": "`Value::clearComments(bool recursive)` removes every comment"
        " from a value, and with `recursive` from all values inside it, and"
        " returns how many comments it removed",
    },
]


def _public_names(text: str) -> list[str]:
    """Types, free functions and aliases declared directly in a namespace,
    plus the types a file defines (OurReader, BuiltStyledStreamWriter, ...)."""
    names: list[str] = []
    code = mask(text).split("\n")
    for scopes, line in zip(line_scopes(text), code, strict=True):
        if not line.strip() or any(s.kind == "function" for s in scopes):
            continue
        if line.rstrip().endswith(",") and "(" not in line:  # a parameter list
            continue
        sym = symbol_at(scopes, line)
        if sym and "::" not in sym and sym not in KEYWORDS and not sym.startswith("_"):
            if sym.isupper() or sym in names:
                continue
            names.append(sym)
    return names


def build_code_map(checkout: Path, subsystems: list[Subsystem]) -> CodeMap:
    files = sorted(
        p.relative_to(checkout).as_posix()
        for d in ("include/json", "src/lib_json")
        for p in (checkout / d).glob("*")
        if p.suffix in (".h", ".cpp", ".inl")
    )
    modules = {
        f: _public_names((checkout / f).read_text(errors="replace")) for f in files
    }
    tests = {
        t: (checkout / t).read_text(errors="replace")
        for t in ("src/test_lib_json/main.cpp", "src/jsontestrunner/main.cpp")
        if (checkout / t).exists()
    }
    tests_for = {}
    for f, names in modules.items():
        # a source file is exercised through the names of its header
        names = names + modules.get(HEADER_OF.get(f, ""), [])
        users = [
            t
            for t, body in tests.items()
            if any(re.search(rf"\b{re.escape(n)}\b", body) for n in names[:60])
        ]
        if f.endswith((".h", ".cpp")) and ("reader" in f or "writer" in f):
            users.append("test/runjsontests.py (test/data/*.json)")
        tests_for[f] = users
    return CodeMap(modules=modules, tests_for=tests_for, subsystems=subsystems)
