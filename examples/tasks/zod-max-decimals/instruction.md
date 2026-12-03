# Add a `maxDecimals` check to zod number schemas

You are working in a checkout of [zod](https://github.com/colinhacks/zod)
at `/app` (version v4.5.4). The package source is in
`/app/packages/zod/src`.

Prices, measurements and percentages often allow only a fixed number of
digits after the decimal point. Today that takes a hand-written
`.refine()` in every project, and the easy versions get exponent forms
such as `1e-7` wrong. Add a check for it.

## What to build

Add a method `maxDecimals` to number schemas of the classic API
(`import * as z from "zod/v4"`):

```ts
const price = z.number().min(0).maxDecimals(2);
price.parse(19.99); // 19.99
price.parse(19.999); // throws: "Expected at most 2 decimal places"
```

## Requirements

**R1. Public API.** `ZodNumber` has a method
`maxDecimals(max: number, params?: string | { message?: string })` that
returns a number schema of the same type (`z.ZodNumber` for
`z.number().maxDecimals(2)`), so further checks can be chained after it,
and it can be called more than once.

**R2. Accepted values.** The schema accepts a number when it has at most
`max` digits after the decimal point, and rejects it otherwise.
`maxDecimals(2)` accepts `1.25`, `-1.25`, `7` and `0.1`, and rejects
`1.255` and `0.001`. `maxDecimals(0)` accepts integers only.

**R3. Counting.** Digits are counted in the shortest form JavaScript prints
for the number (`String(value)`), including exponent forms: `1e-7` has 7
digits after the decimal point, `1.5e-3` (that is `0.0015`) has 4,
`2.5e-10` has 11, and `1e21` and `1.25e21` have none.

**R4. Issues.** A rejected value produces one issue with code `"custom"`
at the value's path and the message `Expected at most {max} decimal places`
(for example `Expected at most 2 decimal places`). A string passed as
`params`, or `params.message`, replaces that message; an object without
`message` keeps it. Every other check of the schema works as before: a
value that is not a number still fails with `invalid_type`.

**R5. Invalid limits.** `max` must be a non-negative integer. Any other
value (`-1`, `1.5`, `NaN`, `Infinity`) makes `maxDecimals` throw a
`RangeError` when it is called, with a message that contains the value it
received (as `String(max)` prints it).

## Constraints

- Do not change the behaviour of anything that exists today. The existing
  tests must keep passing. Run them with
  `pnpm exec vitest run --project zod` from `/app`; the run includes
  vitest's typecheck of the test files.
- Do not add dependencies.
- You do not need to change zod/mini, add documentation or a changelog
  entry.
