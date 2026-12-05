# Add a `z.isbn()` string format

## Context

The zod repository is checked out at `/app` (version v4.5.4). The package
source lives in `/app/packages/zod/src`; the classic API is what
`import * as z from "zod"` (or `"zod/v4"`) returns.

## Why

Book catalogues, library systems and shop back-ends receive ISBNs in forms
and API payloads. Today users write their own regex plus a hand-rolled
check-digit routine, and most of those accept typos that a real check digit
would catch. Zod already ships checksum-aware formats such as
`z.creditCard()`; an ISBN format belongs next to it.

## What to build

Add a string format `z.isbn()` with a new schema class `z.ZodISBN`. It
accepts ISBN-10 and ISBN-13 values, bare or hyphenated, verifies the check
digit (and the 978/979 prefix of an ISBN-13), and fails with an
`invalid_format` issue whose `format` is `"isbn"`. An optional
`version: 10 | 13` restricts it to one kind. It also takes part in JSON
Schema conversion in both directions.

```ts
z.isbn().parse("978-0-306-40615-7");          // "978-0-306-40615-7"
z.isbn().parse("080442957X");                 // "080442957X"
z.isbn().safeParse("9780306406158").success;  // false (wrong check digit)
z.isbn({ version: 13 }).safeParse("0306406152").success; // false (ISBN-10)

z.toJSONSchema(z.isbn());
// { $schema: ..., type: "string", format: "isbn", pattern: "..." }
```

## Requirements

Below, "the digits" of a string means the string with every `-` removed.
"Accepted" means `parse` succeeds; "rejected" means `safeParse` returns
`success: false`.

**R1. Factory, class and types.** `z.isbn(params?)` is exported from `zod`
(and `zod/v4`) and returns an instance of the new exported schema class
`z.ZodISBN` (`z.isbn() instanceof z.ZodISBN`). Its static return type is
`z.ZodISBN`, and `z.input`/`z.output` of the schema are both `string`.
`params` is either an error-message string or an object taking the same
params as the other string formats (`error`, `message`, `abort`), with the
same effect (a custom message replaces the issue's message; `abort: true`
stops later checks such as a chained `.refine()` from running after the
ISBN check fails), plus `version?: 10 | 13 | undefined`. Passing any other `version` value, for
example `z.isbn({ version: 11 })` or `z.isbn({ version: null })`, is a TypeScript error.

**R2. ISBN-10 check digit.** If the digits are nine ASCII digits (`0`-`9`)
followed by one ASCII digit or an uppercase `X`, the string is accepted
exactly when the sum of `(11 - i) * v_i` over positions `i = 1..10` is
divisible by 11, where `v_i` is the digit's value and `X` counts as 10.
Otherwise it is rejected. `0306406152`, `080442957X` and `1566199093` are
accepted; `0306406153`, `030640615X` and `0804429579` are rejected.

**R3. ISBN-13 check digit.** If the digits are 13 ASCII digits, the string
is accepted only when the sum of `v_i * w_i` over positions `i = 1..13` is
divisible by 10, where `w_i` is 1 at odd positions (1, 3, ..., 13) and 3 at
even positions. A wrong check digit is rejected. `9780306406157` and
`9791090636071` are accepted; `9780306406158` is rejected. The same holds
for a schema compiled with `z.compile`: `z.compile(z.isbn())` also rejects
`9780306406158`.

**R4. ISBN-13 prefix.** An ISBN-13's digits must start with `978` or `979`.
Thirteen digits with a correct check digit but any other prefix, such as
`9770306406158`, `1234567890128` or `0000000000000`, are rejected, also by
a schema compiled with `z.compile`.

**R5. Hyphens.** A hyphen-minus (`-`) may appear between any two characters,
any number of times: `978-0-306-40615-7`, `978-0306406157`,
`9-7-8-0-3-0-6-4-0-6-1-5-7` and `0-8044-2957-X` are accepted. A hyphen at
the start, a hyphen at the end, or two hyphens in a row make the string
invalid (`-0306406152`, `0306406152-`, `978--0306406157` are rejected).

**R6. Other characters and lengths.** Every other character is rejected:
spaces and other whitespace (including leading or trailing whitespace),
lowercase `x`, an `X` anywhere except as the last character of a
10-character ISBN (so never in an ISBN-13), an `ISBN` prefix or label
(`ISBN 9780306406157`, `ISBN-13: 978-0-306-40615-7`), other dash characters
such as `–` (U+2013) or `‐` (U+2010 HYPHEN), non-ASCII digits such as
full-width digits, `+`, `.` and `_`. The digits must be exactly 10 or 13
characters long; the empty string and every other length are rejected.

**R7. Output unchanged.** Parsing a valid ISBN returns the input string
exactly as given. Hyphens are kept; nothing is added, removed or
normalised. The same holds for a schema compiled with `z.compile`.

**R8. Failure issue.** Every rejected string (wrong check digit, wrong
prefix, bad hyphen, bad character, bad length, however long the string is)
produces exactly one issue,
with `code: "invalid_format"`, `format: "isbn"` and, when parsed at the
root, `path: []`.

**R9. `version` option.** With `version: 10` only valid ISBN-10s are
accepted; with `version: 13` only valid ISBN-13s are accepted. A valid ISBN
of the other kind is rejected with the single issue described in R8. With
`version` omitted or `undefined`, both kinds are accepted. R2 to R6 apply
whatever the version. The same holds for a schema compiled with
`z.compile`: `z.compile(z.isbn({ version: 13 }))` rejects valid ISBN-10s.

**R10. Invalid `version`.** Calling `z.isbn` with a `version` that is not
`undefined`, the number `10` or the number `13` throws an `Error`
immediately, at construction. Its message is exactly
`Invalid ISBN version: <value>`, with the value interpolated as in a
template string:

```
Invalid ISBN version: 11
Invalid ISBN version: 0
Invalid ISBN version: 10
Invalid ISBN version: null
```

(the third is for the string `"10"`, which is not a valid version; the last
is for `null`, which is not `undefined`).

**R11. JSON Schema output.** `z.toJSONSchema(z.isbn(...))` produces
`type: "string"`, `format: "isbn"` and a string `pattern`, for every
`version`. `new RegExp(pattern)` (no flags) matches exactly the strings that
satisfy the hyphen, character and length rules of R5 and R6 for the
accepted version(s); the check digit and the 978/979 prefix are not part of
the pattern, so `9780306406158` matches it. With `version: 10` the pattern
matches no 13-digit string; with `version: 13` it matches no 10-character
string. The same `format` and `pattern` are emitted when the ISBN check is
combined with other string checks or attached to a plain string schema:
`z.toJSONSchema(z.isbn().max(17))` also has `maxLength: 17`, and
`z.toJSONSchema(z.string().check(z.isbn({ version: 13 })))` has the same
`format` and `pattern` as `z.toJSONSchema(z.isbn({ version: 13 }))`.

**R12. JSON Schema input.** `z.fromJSONSchema` maps `format: "isbn"` on a
string schema to the ISBN check:
`z.fromJSONSchema({ type: "string", format: "isbn" })` accepts valid ISBN-10s
and ISBN-13s and rejects strings that fail R2 to R6. Because
`fromJSONSchema` already applies a string schema's `pattern`, the round trip
`z.fromJSONSchema(z.toJSONSchema(z.isbn({ version: 13 })))` rejects valid
ISBN-10s, and the `version: 10` round trip rejects valid ISBN-13s.

## Constraints

- All existing behaviour and tests must keep working. Run the suite from
  `/app` with `pnpm exec vitest run --project zod` (it includes a TypeScript
  typecheck of the test files).
- No new dependencies; the code must run in browsers as well as Node.
- The default error message text is not part of this task. If you add a
  name for the format to the English locale, note that the existing locale
  tests require every other locale to translate it too.
- Adding the format to `zod/mini`, the AOT compiler fast path, docs or a
  changelog is not required.
