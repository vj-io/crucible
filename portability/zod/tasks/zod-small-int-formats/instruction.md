# Add 8-bit and 16-bit integer formats: `z.int8()`, `z.uint8()`, `z.int16()`, `z.uint16()`

## Context

The repository is checked out at `/app` (zod v4.5.4). The package source is
in `/app/packages/zod/src`.

## Why

Zod has fixed-width integer schemas for 32 bits (`z.int32()`, `z.uint32()`),
but nothing smaller. Users validating bytes, pixel channels, ports, SQL
`TINYINT`/`SMALLINT` columns or binary protocol fields have to write
`z.int().min(...).max(...)` by hand, which loses the format name, produces no
distinct schema type to dispatch on, and is easy to get off by one.

## What to build

Add four number-format schemas that work exactly like `z.int32()` and
`z.uint32()`, but with 8-bit and 16-bit ranges: each one checks that the
input is an integer inside its range, carries its own format name and its own
static type, and reports its range to `z.toJSONSchema()`.

```ts
import * as z from "zod";

const Color = z.object({ r: z.uint8(), g: z.uint8(), b: z.uint8() });
Color.parse({ r: 255, g: 128, b: 0 }); // ok

z.uint8().safeParse(256); // fails: "Too big: expected number to be <=255"
z.int8().safeParse(1.5); // fails: "Invalid input: expected int, received number"
z.int16().format; // "int16"
z.toJSONSchema(z.uint16()); // { $schema: ..., type: "integer", minimum: 0, maximum: 65535 }
```

| format   | factory      | type          | minimum  | maximum |
| -------- | ------------ | ------------- | -------- | ------- |
| `int8`   | `z.int8()`   | `z.ZodInt8`   | `-128`   | `127`   |
| `uint8`  | `z.uint8()`  | `z.ZodUInt8`  | `0`      | `255`   |
| `int16`  | `z.int16()`  | `z.ZodInt16`  | `-32768` | `32767` |
| `uint16` | `z.uint16()` | `z.ZodUInt16` | `0`      | `65535` |

## Requirements

**R1. Factories and static types.** `zod` (and `zod/v4`) exports the four
factories `z.int8()`, `z.uint8()`, `z.int16()`, `z.uint16()` and the four
types `z.ZodInt8`, `z.ZodUInt8`, `z.ZodInt16`, `z.ZodUInt16` from the table.

- Each factory's return type is exactly its type from the table.
- `z.ZodInt8` extends `z.ZodNumberFormat<"int8">`, `z.ZodUInt8` extends
  `z.ZodNumberFormat<"uint8">`, and so on, the same way `z.ZodInt32` extends
  `z.ZodNumberFormat<"int32">`. `z.ZodNumberFormat` therefore accepts the four
  new format names as its type argument.
- The format is part of the type: a schema of one format is not assignable to
  another format's type. For example a `z.ZodUInt8` is not a `z.ZodInt8`, a
  `z.ZodInt8` is not a `z.ZodInt16`, and a `z.ZodInt16` is not a `z.ZodInt32`.
- The input and output types (`z.input<...>`, `z.output<...>`, `z.infer<...>`)
  are `number`.
- At runtime the returned schema is an instance of `z.ZodNumberFormat` and of
  `z.ZodNumber` (`instanceof`).
- Each factory takes the same optional argument as `z.int32()`: a string, or
  an object with `error` (a string, or a function returning a string) or
  `message`. That text becomes the message of every issue the schema raises,
  including out-of-range, non-integer and non-number issues (so
  `z.int16("Custom").safeParse("x")` fails with the message `Custom`). As with
  `z.int32()`, an `error` function is called for each issue with that issue,
  so `z.uint8({ error: (iss) => iss.code })` gives the message `too_big` for
  `256` and `invalid_type` for `0.5` and for `"x"`.

**R2. Accepted range.** Each schema accepts every integer in its inclusive
range from the table (both bounds included) and returns the input unchanged.
This includes `-0`, an integer inside every range: it is accepted and
returned as `-0`, not `0`, as `z.uint32()` does. A schema compiled with
`z.compile()` accepts the same values and returns them unchanged.

**R3. Out-of-range integers.** For an integer inside JavaScript's safe-integer
range:

- below the minimum, parsing fails with exactly one issue that has
  `code: "too_small"`, `origin: "number"`, `minimum: <minimum>`,
  `inclusive: true` and the message
  ```
  Too small: expected number to be >=<minimum>
  ```
  for example `Too small: expected number to be >=-128` for `z.int8()`;
- above the maximum, parsing fails with exactly one issue that has
  `code: "too_big"`, `origin: "number"`, `maximum: <maximum>`,
  `inclusive: true` and the message
  ```
  Too big: expected number to be <=<maximum>
  ```
  for example `Too big: expected number to be <=255` for `z.uint8()`.

A value that fits a wider format but not this one (for example `128` for
`z.int8()`, `-1` for `z.uint8()`, `65536` for `z.uint16()`) is out of range,
and so is every safe integer however far outside the range (for example
`2147483648`, `4294967296`, `-2147483649` and `-4294967296`). A schema
compiled with `z.compile()` fails with the same issue.

**R4. Non-integers and non-numbers.**

- A finite number that is not an integer (for example `0.5`, `-0.5`,
  `127.5`, `1000000.5`, `3000000000.5`, `-3000000000.5`, `1e-10`) fails with
  exactly one issue that has
  `code: "invalid_type"`, `expected: "int"`, `format` set to the schema's
  format name (`"int8"`, `"uint8"`, `"int16"` or `"uint16"`) and the message
  ```
  Invalid input: expected int, received number
  ```
  This holds whatever the value's magnitude: no `too_small` or `too_big`
  issue is added for a non-integer, even one outside the range. A schema
  compiled with `z.compile()` fails with the same issue.
- An input that is not a number (a string, including a numeric string such as
  `"12"`, a boolean, a bigint, `null`, `undefined`, an array, `NaN`,
  `Infinity`) fails exactly as it does for `z.number()`: one issue with
  `code: "invalid_type"` and `expected: "number"`. There is no coercion. For a
  string the message is
  ```
  Invalid input: expected number, received string
  ```
  A schema compiled with `z.compile()` fails the same way.

**R5. Introspection.** Like other number schemas, each new schema exposes:

- `.format`: its format name (`"int8"`, `"uint8"`, `"int16"` or `"uint16"`);
- `.minValue`: its range minimum from the table;
- `.maxValue`: its range maximum from the table;
- `.isInt`: `true`.

**R6. JSON Schema bounds.** `z.toJSONSchema()` (default options) renders each
schema as exactly

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "integer",
  "minimum": <minimum>,
  "maximum": <maximum>
}
```

- Bounds chained with `.min()` / `.max()` narrow the emitted `minimum` /
  `maximum` when they are tighter than the format's range and never widen
  them: `z.uint8().max(100)` renders `minimum: 0, maximum: 100`, and
  `z.int16().min(-50000).max(40000)` renders `minimum: -32768, maximum: 32767`.
- As a property of an object schema, the property renders as
  `{ "type": "integer", "minimum": ..., "maximum": ... }` (for example
  `z.object({ level: z.int8().min(-10) })` gives the property
  `{ "type": "integer", "minimum": -10, "maximum": 127 }`); the object's own
  keywords are unchanged.

**R7. Refinements after a range issue.** As with `z.int32()`, an
out-of-range issue does not stop the schema's later checks: a refinement
chained with `.refine()` still runs on an out-of-range integer, however far
outside the range. For example `z.uint8().refine(() => false).safeParse(256)`
fails with two issues, the `too_big` issue followed by the refinement's
`custom` issue (below the minimum, `too_small` followed by `custom`); the same
holds for `4294967296` and `-4294967296`.

## Constraints

- All existing behaviour and tests must keep working, including `z.int32()`,
  `z.uint32()` and the other number formats. Run the suite from `/app` with
  `pnpm exec vitest run --project zod`.
- The suite also runs vitest's type checking, so the package source must keep
  type-checking with the new format names everywhere the existing number
  formats are handled.
- No new dependencies. The code must run in browsers as well as Node.
- Adding the factories to `zod/mini`, documentation and changelog entries are
  not required.
