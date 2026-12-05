# Key-count checks for `z.record()`

## Context

The repository is checked out at `/app`. It is Zod at version v4.5.4; the package source lives in `/app/packages/zod/src`. The schemas below are the classic API, imported as `import * as z from "zod/v4"` (or `"zod"`).

## Why

Records are Zod's dictionaries: tag maps, translation tables, per-user settings. Users often need to bound how many entries such a dictionary may have ("at least one locale", "at most 50 tags"), but record schemas have no way to say so. Arrays, sets and maps all have `.min()`, `.max()` and a fixed-size check; records need a `.refine()` with a hand-written message, which produces a generic `custom` issue and nothing in the generated JSON Schema.

## What to build

Record schemas (`ZodRecord`, returned by `z.record()`, `z.partialRecord()` and `z.looseRecord()`) gain three methods, `.min(n)`, `.max(n)` and `.size(n)`, that bound the number of keys of the parsed record. A violation is reported as a `too_small` or `too_big` issue with `origin: "record"` and an English message counted in keys. `z.toJSONSchema()` reports the bounds as `minProperties` and `maxProperties`.

```ts
const Tags = z.record(z.string(), z.string()).min(1).max(3);

Tags.parse({ env: "prod" }); // { env: "prod" }
Tags.safeParse({}).error?.issues;
// [{ origin: "record", code: "too_small", minimum: 1, inclusive: true, path: [],
//    message: "Too small: expected record to have >=1 keys" }]

z.toJSONSchema(z.record(z.string(), z.number()).size(2));
// { ..., type: "object", minProperties: 2, maxProperties: 2, ... }
```

## Requirements

In the messages below, `<n>` stands for the number passed to the method, written in decimal. The unit is always `keys`, whatever the number (`<=0 keys`, `>=1 keys`). The bound is used as given, without rounding: `.min(1.5)` rejects a record with one key and reports `minimum: 1.5` and `>=1.5 keys`. An issue described below is exactly what appears in `error.issues` of a failed `safeParse()`: the listed properties and nothing else.

**R1. Minimum key count.** `.min(n)` accepts a parsed record with `n` or more keys and returns the parsed value unchanged (symbol keys included). A record with fewer than `n` keys fails with exactly one issue:

```ts
{ origin: "record", code: "too_small", minimum: n, inclusive: true, path: [], message }
```

It has no `exact` property. The message is:

```
Too small: expected record to have >=<n> keys
```

**R2. Maximum key count.** `.max(n)` accepts a parsed record with `n` or fewer keys and returns the parsed value unchanged. A record with more than `n` keys fails with exactly one issue:

```ts
{ origin: "record", code: "too_big", maximum: n, inclusive: true, path: [], message }
```

It has no `exact` property, also when `n` is `0` (`.max(0)` is an upper bound, not a fixed size), and also when `.min()` set the same bound (`.min(2).max(2)` reports the R1 or R2 issue, never the exact one of R3). Each `.max()` reports its own `n`, even when a stricter `.max()` is also applied (see R4). The message is:

```
Too big: expected record to have <=<n> keys
```

**R3. Exact key count.** `.size(n)` accepts a parsed record with exactly `n` keys. A record with fewer keys fails with exactly one issue

```ts
{ origin: "record", code: "too_small", minimum: n, inclusive: true, exact: true, path: [], message }
```

with the message

```
Too small: expected record to have exactly <n> keys
```

and a record with more keys fails with exactly one issue

```ts
{ origin: "record", code: "too_big", maximum: n, inclusive: true, exact: true, path: [], message }
```

with the message

```
Too big: expected record to have exactly <n> keys
```

**R4. What is counted.** The count is the number of own keys of the *parsed* record, that is the output after the key schema and value schema have run, with string keys and symbol keys both counted. Consequently:

- input keys that the key schema maps to the same output key count once: `z.record(z.string().toLowerCase(), z.number())` parses `{ A: 1, a: 2 }` to `{ a: 2 }`, which has one key;
- symbol keys count: `z.record(z.symbol(), z.number())` and records whose key schema accepts both strings and symbols count every symbol key of the result;
- keys that `z.looseRecord()` passes through unchanged count;
- keys whose parsed value is `undefined` count, since they are still own keys of the result;
- for `z.partialRecord()`, only the keys present in the result count.

The check runs whenever the parsed value is a plain object, even when some values failed validation; its issue is then reported after those value issues (as array length checks already do). For example, `z.record(z.string(), z.number()).max(1)` given `{ a: "x", b: 2 }` reports an `invalid_type` issue at path `["a"]` followed by the R2 `too_big` issue at path `[]`. A key-count issue does not stop later checks either: `z.record(z.string(), z.number()).min(1).refine(() => false, "r")` given `{}` reports the R1 issue followed by the custom `"r"` issue. Later key-count checks run too, each reporting its own bound in the order applied: `.max(3).max(2)` given four keys reports the R2 issue for `3` followed by the one for `2`, and `.min(3).min(2)` given `{}` reports two `too_small` issues. When the input is not a plain object (a string, an array, `null`, `undefined`, a number, a `Map`, a `Set`, a `Date`, a class instance, ...), the key count is not checked: only the record's existing single `invalid_type` issue is reported.

**R5. Parameters and types.** Each method takes the bound as a `number` and an optional second argument, like `.min()` on arrays:

- a string, used as the issue's message;
- or an object with `message` (a string), or with `error` (a string, or a function that receives the issue, including its `code`, and returns the message).

Each method returns a new `ZodRecord` instance and leaves the schema it was called on unchanged (the original still accepts what it accepted before). The returned schema keeps the same `keyType` and `valueType` objects and everything else the original had: its earlier checks, and the partial or loose behaviour of a `z.partialRecord()` or `z.looseRecord()` schema. Its static type is the type of the schema the method was called on (for example `z.ZodRecord<z.ZodString, z.ZodNumber>` stays `z.ZodRecord<z.ZodString, z.ZodNumber>`, and a `z.partialRecord()` schema keeps its partial output type), so `z.input` and `z.output` are unchanged and the methods can be chained: `z.record(z.string(), z.number()).min(1).max(3)`.

**R6. JSON Schema.** `z.toJSONSchema()` of a record schema with these checks keeps everything it emits today (`type: "object"`, `additionalProperties`, `propertyNames`, `patternProperties` for a `z.looseRecord()` with a regex key schema, ...) and adds, for every kind of record schema (including `z.partialRecord()` and records whose key schema is a `z.enum()` or `z.literal()`) and every `target` option (`"draft-04"`, `"draft-07"`, `"draft-2020-12"`, `"openapi-3.0"`):

- `minProperties`: the bound from `.min()` or `.size()`;
- `maxProperties`: the bound from `.max()` or `.size()`.

A bound of `0` is emitted like any other (`.max(0)` emits `maxProperties: 0`). When several bounds of one side are applied, the strictest wins whatever the order: the largest minimum and the smallest maximum (`.min(4).min(2).max(6).max(9)` and `.min(2).min(4).max(9).max(6)` both emit `minProperties: 4` and `maxProperties: 6`). A `.size(n)` bound counts on both sides like any other: `.min(4).size(2)` emits `minProperties: 4` and `maxProperties: 2`, and `.min(2).size(4)` emits `4` for both. A side without a bound is not emitted at all (`.min(2)` alone emits no `maxProperties` key).

## Constraints

- Records without these methods behave exactly as before, and every existing test keeps passing. Run the suite from `/app` with `pnpm exec vitest run --project zod`; it includes type checking of the test files.
- Making the English messages count records in `keys` means every bundled locale must also give a localized message for a `too_small` or `too_big` issue whose origin is `"record"`. The existing locale parity test enforces this; the wording in other languages is otherwise up to you.
- No new dependencies. The `zod/mini` API, documentation and changelog do not need to change.
