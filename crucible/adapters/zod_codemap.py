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

# Seed ideas for the variation planner, per subsystem. Novelty checked on
# 2026-12-03 with `git grep` of the new names and behaviour over the source,
# the tests and the docs at the pin (e8e206fa) and at upstream HEAD
# 9758cb66f47e82328f80ca59974dad0707f9ed48 (159 commits later), and
# `git log -G` over e8e206fa..9758cb66: none exists. Left out because they
# exist upstream or as commented-out sketches at the pin: z.iban,
# z.currencyCode, .validate(), .properties(), array .unique(), .coalesce().
SEED_IDEAS: list[dict[str, str]] = [
    {
        "name": "isbn",
        "subsystem": "string-formats",
        "change_kind": "new-public-api",
        "depth": "paired",
        "text": "a `z.isbn()` string format, optionally `z.isbn({ version: 10 })`"
        " or `13`, that accepts bare or hyphenated ISBNs, verifies the check"
        ' digit and fails with `invalid_format` and `format: "isbn"`',
    },
    {
        "name": "int8",
        "subsystem": "number-checks",
        "change_kind": "new-public-api",
        "depth": "paired",
        "text": "fixed-width integer formats `z.int8()`, `z.uint8()`, `z.int16()`"
        " and `z.uint16()`, mirroring `z.int32()`: integer and range checks,"
        " their own format types, and JSON Schema minimum and maximum",
    },
    {
        "name": "clamp",
        "subsystem": "number-checks",
        "change_kind": "extension",
        "depth": "paired",
        "text": "a `.clamp(min, max)` method on `z.number()` that replaces an"
        " out-of-range value by the nearest bound instead of raising an issue,"
        " and throws when the schema is built with min > max",
    },
    {
        "name": "deepRequired",
        "subsystem": "objects",
        "change_kind": "new-public-api",
        "depth": "isolated",
        "text": "a `z.deepRequired(schema)` function, the counterpart of"
        " `z.deepPartial()`, that makes every nested object key required through"
        " arrays, unions, records, wrappers and lazies, with a matching type",
    },
    {
        "name": "pick-key-arrays",
        "subsystem": "objects",
        "change_kind": "extension",
        "depth": "paired",
        "text": "`ZodObject.pick()` and `.omit()` also accept a readonly array of"
        ' keys (`User.pick(["id", "name"])`), with the same inferred shape'
        " and the same unknown-key error as the object-mask form",
    },
    {
        "name": "record-key-count",
        "subsystem": "collections",
        "change_kind": "extension",
        "depth": "cross-cutting",
        "text": "`z.record()` gains `.min(n)`, `.max(n)` and `.size(n)` key-count"
        ' checks that report `too_small`/`too_big` with `origin: "record"`,'
        " English messages in keys, and JSON Schema minProperties/maxProperties",
    },
    {
        "name": "or-flattens-union",
        "subsystem": "unions",
        "change_kind": "behaviour-change",
        "depth": "paired",
        "text": "`.or(x)` on a plain `z.union()` without checks appends `x` to the"
        " union's options (typed as a flat tuple) instead of nesting a new"
        " union, so issues and JSON Schema `anyOf` come out flat",
    },
    {
        "name": "discriminated-extract",
        "subsystem": "unions",
        "change_kind": "extension",
        "depth": "paired",
        "text": "`z.discriminatedUnion()` gains `.extract(values)` and"
        " `.exclude(values)`, like `z.enum()`: a new discriminated union keeping"
        " or dropping the options with those discriminator values, typed narrow",
    },
    {
        "name": "flatten-full-path",
        "subsystem": "errors",
        "change_kind": "extension",
        "depth": "paired",
        "text": "`z.flattenError(error, { fullPath: true })` and"
        " `ZodError.flatten()` with that option key `fieldErrors` by each"
        " issue's whole path (`address.street`, `items[0].name`), not its first key",
    },
    {
        "name": "size-messages-received",
        "subsystem": "errors",
        "change_kind": "behaviour-change",
        "depth": "isolated",
        "text": "the English `too_big` and `too_small` messages also say what was"
        " received when the input is known (`expected string to have <=5"
        " characters, received 8`), with singular units for a bound of 1",
    },
    {
        "name": "openapi-discriminator",
        "subsystem": "json-schema",
        "change_kind": "behaviour-change",
        "depth": "paired",
        "text": 'with `target: "openapi-3.0"`, `z.toJSONSchema()` emits an OpenAPI'
        " `discriminator: { propertyName }` next to the `oneOf` of a"
        " discriminated union, with a `mapping` when every option has an id",
    },
    {
        "name": "default-deep-clone",
        "subsystem": "transforms",
        "change_kind": "behaviour-change",
        "depth": "paired",
        "text": "non-function `.default()` and `.prefault()` values are deep-cloned"
        " (objects, arrays, Maps, Sets, Dates) on every parse instead of"
        " shallow-cloned, so mutating a nested default never leaks into later parses",
    },
]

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
        exported = set(names)
        # A test named after one of the module's names (number.test.ts for
        # `number`) or importing it by path comes first, then by names used.
        scored = [
            (
                1000 * (_stem(t) in exported or mod in used) + len(used & exported),
                t,
            )
            for t, used in uses.items()
            if version in t
        ]
        ranked = [t for n, t in sorted(scored, key=lambda x: (-x[0], x[1])) if n]
        if ranked:
            tests_for[mod] = ranked
    return CodeMap(modules=modules, tests_for=tests_for, subsystems=subsystems)


def _stem(test: str) -> str:
    return test.rsplit("/", 1)[-1].split(".", 1)[0]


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
