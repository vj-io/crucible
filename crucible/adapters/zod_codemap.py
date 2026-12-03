"""Code map, subsystems and planner seed ideas for zod, read as text."""

from __future__ import annotations

import re
from pathlib import Path

from crucible.adapters.base import CodeMap, Subsystem
from crucible.adapters.zod_lang import NAMESPACES, SRC, code_tokens, names_used

C, K, M = f"{SRC}/v4/classic", f"{SRC}/v4/core", f"{SRC}/v4/mini"

SUBSYSTEMS = [
    Subsystem(
        "string-formats",
        "String checks and formats",
        [
            f"{K}/checks.ts",
            f"{K}/regexes.ts",
            f"{K}/schemas.ts",
            f"{C}/schemas.ts",
            f"{C}/iso.ts",
        ],
        "string validations and string formats (z.email(), z.uuid(), ...) with their regexes",
    ),
    Subsystem(
        "number-checks",
        "Numbers, bigints and dates",
        [f"{K}/checks.ts", f"{K}/schemas.ts", f"{C}/schemas.ts", f"{C}/coerce.ts"],
        "numeric, bigint and date checks and coercion",
    ),
    Subsystem(
        "objects",
        "Object schemas",
        [f"{K}/schemas.ts", f"{C}/schemas.ts", f"{K}/util.ts", f"{K}/api.ts"],
        "object shapes, unknown keys and shape helpers (pick, omit, extend, partial)",
    ),
    Subsystem(
        "collections",
        "Arrays, tuples, records, maps and sets",
        [f"{K}/schemas.ts", f"{C}/schemas.ts", f"{K}/checks.ts"],
        "container schemas and their size and element checks",
    ),
    Subsystem(
        "unions",
        "Unions and intersections",
        [f"{K}/schemas.ts", f"{C}/schemas.ts", f"{K}/api.ts"],
        "unions, discriminated unions and intersections",
    ),
    Subsystem(
        "errors",
        "Errors and issue formatting",
        [f"{K}/errors.ts", f"{C}/errors.ts", f"{SRC}/v4/locales/en.ts", f"{K}/util.ts"],
        "ZodError, issue shapes, messages and the flatten/treeify/prettify formatters",
    ),
    Subsystem(
        "json-schema",
        "JSON Schema conversion",
        [
            f"{K}/to-json-schema.ts",
            f"{K}/json-schema-processors.ts",
            f"{K}/json-schema-generator.ts",
            f"{K}/json-schema.ts",
            f"{C}/from-json-schema.ts",
        ],
        "how schemas become JSON Schema and back",
    ),
    Subsystem(
        "transforms",
        "Transforms, pipes, codecs and defaults",
        [f"{K}/schemas.ts", f"{C}/schemas.ts", f"{K}/api.ts", f"{K}/parse.ts"],
        "transforms, pipes, codecs, defaults, catch and preprocess",
    ),
]

# Seed ideas for the variation planner, per subsystem. Checked against the
# pinned commit and upstream HEAD (see the comment above each group).
SEED_IDEAS: list[dict[str, str]] = []

_EXPORT = re.compile(
    r"^export\s+(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?"
    r"(?:function\*?|class|const|let|var|type|interface|enum)\s+([A-Za-z_$][\w$]*)",
    re.M,
)
_EXPORT_LIST = re.compile(r"^export\s+(?:type\s+)?\{([^}]*)\}", re.M)
# Too many to list one by one: 60 locale message tables and the v3 benchmarks.
_SKIP = (f"{SRC}/v4/locales/", f"{SRC}/v3/benchmarks/", f"{SRC}/locales/")


def module_names(text: str) -> list[str]:
    """Public names a module exports itself: declarations and `export {...}`
    lists (an alias counts under its exported name); `_` names are internal."""
    names = [m.group(1) for m in _EXPORT.finditer(text)]
    for m in _EXPORT_LIST.finditer(text):
        for item in m.group(1).split(","):
            words = item.replace("type ", " ").split()
            if words:
                names.append(words[-1])
    return sorted({n for n in names if not n.startswith("_")})


def _is_test(rel: str) -> bool:
    return "/tests/" in rel or ".test." in rel


def build_code_map(checkout: Path, subsystems: list[Subsystem]) -> CodeMap:
    """Exported names per source module, and per module the test files (of
    the same zod version, v3 or v4) that use the most of its names."""
    root = checkout / SRC
    modules: dict[str, list[str]] = {}
    for p in sorted(root.rglob("*.ts")):
        rel = p.relative_to(checkout).as_posix()
        if _is_test(rel) or (rel.startswith(_SKIP) and not rel.endswith("/index.ts")):
            continue
        names = module_names(p.read_text(encoding="utf-8"))
        if names:
            modules[rel] = names
    uses: dict[str, set[str]] = {}
    for p in sorted(root.rglob("*.test.ts")):
        rel = p.relative_to(checkout).as_posix()
        text = p.read_text(encoding="utf-8")
        uses[rel] = names_used(text, NAMESPACES) | _relative_imports(text, p, checkout)
    tests_for: dict[str, list[str]] = {}
    for mod, names in modules.items():
        version = "/v3/" if "/v3/" in mod else "/v4/"
        scored = [
            (len(used & set(names)) + 10 * (mod in used), t)
            for t, used in uses.items()
            if version in t
        ]
        ranked = [t for n, t in sorted(scored, key=lambda x: (-x[0], x[1])) if n]
        if ranked:
            tests_for[mod] = ranked[:12]
    return CodeMap(modules=modules, tests_for=tests_for, subsystems=subsystems)


def _relative_imports(text: str, test: Path, checkout: Path) -> set[str]:
    """Source modules a test imports by relative path (`../schemas.js`)."""
    out = set()
    toks = code_tokens(text)
    for i, t in enumerate(toks[:-1]):
        if t.text == "from" and toks[i + 1].kind == "string":
            spec = toks[i + 1].text[1:-1]
            if spec.startswith("."):
                target = (test.parent / spec).resolve().with_suffix(".ts")
                try:
                    out.add(target.relative_to(checkout.resolve()).as_posix())
                except ValueError:
                    pass
    return out
