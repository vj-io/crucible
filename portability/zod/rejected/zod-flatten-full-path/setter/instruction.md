# Add a `fullPath` option to `z.flattenError()` and `ZodError.flatten()`

## Context

The Zod repository is checked out at `/app` (version v4.5.4). The package
source lives in `/app/packages/zod/src`; the `zod/v4` entry point exports the
classic API as `z`, and `z.core` exposes the core API (`zod/v4/core`).

## Why

`z.flattenError()` (and the `ZodError.flatten()` method) keys `fieldErrors` by
the first segment of each issue's path, so every error inside a nested object
or array collapses onto its top-level field: an error at `address.street` and
one at `address.city` both land under `address`, and the caller can no longer
tell which input was wrong. Forms with nested fields need one flat map keyed by
the whole path, written the same way `z.prettifyError()` already prints paths.

## What to build

Add an optional options object to `z.flattenError()` (the same function is
`z.core.flattenError()`) and to the `flatten()` method of `z.ZodError`. Its only
option is `fullPath`. When `fullPath` is `true`, each issue with a non-empty path
is listed in `fieldErrors` under its whole path rendered by the existing
`z.core.toDotPath()` function, instead of under its first path segment. The
options object is the second argument when no mapper is given, and the third
argument after the mapper otherwise. Without the option, nothing changes.

```ts
const schema = z.object({
  address: z.object({ street: z.string() }),
  items: z.array(z.object({ name: z.string() })),
});
const error = schema.safeParse({ address: { street: 1 }, items: [{ name: 2 }] }).error!;

z.flattenError(error, { fullPath: true });
// {
//   formErrors: [],
//   fieldErrors: {
//     "address.street": ["Invalid input: expected string, received number"],
//     "items[0].name": ["Invalid input: expected string, received number"],
//   },
// }

z.flattenError(error, (issue) => issue.code, { fullPath: true });
error.flatten({ fullPath: true });
error.flatten((issue) => issue.code, { fullPath: true });
```

## Requirements

**R1. Whole-path keys.** With `{ fullPath: true }`, every issue in
`error.issues` whose `path` is non-empty is listed in `fieldErrors` under the
key `z.core.toDotPath(issue.path)` (the same text `z.prettifyError()` prints
after `→ at`), not under its first path segment. Plain string segments are
joined with `.`: `["name"]` gives `"name"`, `["address", "zip", "code"]` gives
`"address.zip.code"`.

**R2. Array indices.** A number segment is written as `[<number>]` with no dot
before it: `["items", 0, "tags", 1]` gives `"items[0].tags[1]"`, and a path that
starts with numbers, such as `[1, 1]` from a top-level array, gives `"[1][1]"`.

**R3. String segments.** A string segment made only of the characters `A`-`Z`,
`a`-`z`, `0`-`9`, `_` and `$` (including digit-only strings such as the record
key `"0"`, and the empty string) is a plain segment: it is appended as is,
preceded by `.` unless it is the first thing in the key. Any other string
segment is written as `[` + `JSON.stringify(segment)` + `]` with no dot before
it. Examples:

| path | key |
| --- | --- |
| `["scores", "0"]` | `scores.0` |
| `["7"]` | `7` |
| `["0abc", "1"]` | `0abc.1` |
| `["meta", "$ref"]` | `meta.$ref` |
| `["headers", "content-type"]` | `headers["content-type"]` |
| `["user.name"]` | `["user.name"]` |
| `["first name"]` | `["first name"]` |
| `["café"]` | `["café"]` |
| `["say", 'a"b']` | `say["a\"b"]` |

**R4. Symbol segments.** A symbol segment is written as `[` +
`JSON.stringify(String(symbol))` + `]` with no dot before it:
`["config", Symbol("secret")]` gives `config["Symbol(secret)"]`, and
`[Symbol("top")]` gives `["Symbol(top)"]`.

**R5. Form errors.** With `{ fullPath: true }`, issues whose `path` is empty
(`[]`) go to `formErrors`, in issue order, and add no key to `fieldErrors`. An
issue whose path is non-empty always goes to `fieldErrors`, even when its key is
the empty string: the path `[""]` gives the key `""`.

**R6. Grouping.** Issues with the same key are collected into one array, in
the order they appear in `error.issues`. Issues that only share leading
segments get separate keys: the paths `["a", "b"]`, `["a"]` and `["a", "c"]`
give the three keys `"a.b"`, `"a"` and `"a.c"`.

**R7. One entry per issue.** Each issue in `error.issues` produces exactly one
entry. An `invalid_union` issue is listed under its own path with its own
message; the issues nested in its `errors` arrays are not added to the result.
For example, `z.object({ pet: z.union([z.object({ name: z.string() }),
z.object({ id: z.number() })]) })` parsing `{ pet: {} }` gives `fieldErrors`
equal to `{ pet: [<the union issue's message>] }`, with no `"pet.name"` or
`"pet.id"` key.

**R8. Mapper.** `z.flattenError(error, mapper, { fullPath: true })` stores
`mapper(issue)` for every issue, in both `formErrors` and `fieldErrors`.
`undefined` in the mapper position (`z.flattenError(error, undefined,
{ fullPath: true })`) stores each issue's `message`, like the call without a
mapper.

**R9. `ZodError.flatten()`.** On a `z.ZodError` (including errors returned by
`safeParse` and errors built with `new z.ZodError(issues)`),
`error.flatten(options)` and `error.flatten(mapper, options)` (with `mapper`
possibly `undefined`) return the same result as `z.flattenError(error, options)`
and `z.flattenError(error, mapper, options)`.

**R10. Off by default.** With `{ fullPath: false }`, `{ fullPath: undefined }`,
an empty options object `{}`, or no options at all, `z.flattenError()` and
`error.flatten()` behave exactly as before: an issue with a non-empty path is
listed under its first path segment only, so `["address", "street"]` and
`["items", 0, "name"]` give the keys `"address"` and `"items"`. This also holds
with `undefined` as the mapper, e.g. `z.flattenError(error, undefined,
{ fullPath: false })`.

**R11. Inherited member names.** When a key equals the name of an
`Object.prototype` member (for example the paths `["constructor"]`,
`["toString"]`, `["hasOwnProperty"]` or `["__proto__"]`), `fieldErrors` gets an
own, enumerable data property with that name holding the issue's array. No
error is thrown, `fieldErrors` keeps `Object.prototype` as its prototype, and
nothing is added to `Object.prototype`.

**R12. Static types.**
- `zod/v4/core` (so `z.core`) exports the options type
  `$ZodFlattenErrorParams`, equal to `{ fullPath?: boolean | undefined }`, and
  the result type `$ZodFlattenedPathError<U = string>`, equal to
  `{ formErrors: U[]; fieldErrors: { [path: string]: U[] | undefined } }`.
- For an error of type `ZodError<T>` and a mapper returning `U`, the following
  hold for both `z.flattenError(error, ...)` and `error.flatten(...)`:
  - with `{ fullPath: true }` the return type is
    `z.core.$ZodFlattenedPathError<U>`; `U` is `string` without a mapper or
    with `undefined` as the mapper;
  - with `{ fullPath: false }`, `{ fullPath: undefined }` or `{}` the return
    type is `z.core.$ZodFlattenedError<T, U>`, as without options;
  - with a `fullPath` whose type is `boolean`, the return type is
    `z.core.$ZodFlattenedError<T, U> | z.core.$ZodFlattenedPathError<U>`.
- A `fullPath` value that is not a boolean (for example `"yes"` or `1`) is a
  type error.
- The existing signatures (`flattenError(error)`, `flattenError(error,
  mapper)`, `error.flatten()`, `error.flatten(mapper)`) keep their current
  types.

## Constraints

- All existing behaviour and tests must keep working. Run the suite from `/app`
  with `pnpm exec vitest run --project zod`; it includes vitest's typecheck.
- Do not add dependencies. The code must run in browsers as well as Node.
- Do not change `z.formatError()`, `z.treeifyError()`, `z.prettifyError()` or
  `z.core.toDotPath()`.
- Documentation and changelog updates are not required.
