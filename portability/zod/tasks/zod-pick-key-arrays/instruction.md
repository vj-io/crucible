# Key arrays for object shape helpers

## Context

The zod repository is checked out at `/app` (version v4.5.4). The package
source is in `/app/packages/zod/src`; the API below is the classic API
importable as `import * as z from "zod/v4"`.

## Why

`ZodObject`'s shape helpers `.pick()`, `.omit()`, `.partial()`,
`.exactPartial()` and `.required()` take only a mask object such as
`{ id: true, name: true }`. Users who already hold their keys in an array
(a constant list of public fields, the options of an enum, a list built
elsewhere) have to convert it into a mask first, and the conversion loses
the literal key types. Passing the array directly does not work today: it
either fails to compile or fails at parse time with `Unrecognized key: "0"`.

## What to build

Each of the five methods also accepts an array, or readonly array, of keys
of the object's shape, as an alternative to the mask object. An array form
behaves exactly like the mask form that lists the same keys with `true`,
both at runtime and in its static types. The mask form keeps working
unchanged.

```ts
const User = z.object({
  id: z.string(),
  name: z.string(),
  age: z.number(),
  email: z.string().optional(),
});

User.pick(["id", "name"]); // same as User.pick({ id: true, name: true })
User.omit(["age", "email"]); // same as User.omit({ age: true, email: true })
User.partial(["id", "age"]); // same as User.partial({ id: true, age: true })
User.required(["email"]); // same as User.required({ email: true })

const PUBLIC = ["id", "name"] as const;
const Public = User.pick(PUBLIC);
type Public = z.infer<typeof Public>; // { id: string; name: string }
```

## Requirements

In these requirements, "keys" means the array passed to the method, and
"the mask form" means the same method called with an object that maps each
listed key to `true`. Every array form returns a new `ZodObject`, which
parses like any object schema with the resulting `shape` and the original's
unknown-key mode (by default, strip: input keys outside the shape are
dropped from the output, and a missing required key fails the parse).

**R1. Pick by key array.** `ZodObject.pick(keys)` accepts an array or
readonly array (including an `as const` tuple) of keys of the object's
shape. It returns a new `ZodObject` whose `shape` contains exactly the
listed keys, each mapped to the same schema instance as in the original
`shape`. Every key of the shape can be listed, including the empty string
`""`, `"__proto__"` and names of `Object.prototype` members such as
`"hasOwnProperty"`. A key listed more than once is treated as if it
were listed once, and no error is thrown; this holds for all five methods
(`User.pick(["id", "id"])` keeps only `id`).

**R2. Omit by key array.** `ZodObject.omit(keys)` accepts an array or
readonly array of keys of the shape. It returns a new `ZodObject`, never
the original schema instance (not even for `omit([])`), whose `shape`
contains every key of the original, string and symbol keys alike, except
the listed ones, each mapped to the same schema instance as in the original
`shape`. Every key of the shape can be listed, including the empty string
`""` and `"__proto__"`.

**R3. Partial and exactPartial by key array.** `ZodObject.partial(keys)`
and `ZodObject.exactPartial(keys)` accept an array or readonly array of
keys of the shape. Exactly the listed keys are wrapped, in `z.ZodOptional`
for `partial` and in `z.ZodExactOptional` for `exactPartial`, with the
original schema instance as the inner type (`.unwrap()` returns it), as the
mask forms do. A listed key whose schema is already optional is wrapped too.
Every key of the shape can be listed, including `""` and `"__proto__"`.
Every other key keeps the same schema instance.

**R4. Required by key array.** `ZodObject.required(keys)` accepts an array
or readonly array of keys of the shape. Exactly the listed keys are wrapped
in `z.ZodNonOptional`, with the original schema instance as the inner type
(`.unwrap()` returns it), as the mask form does. A listed key whose schema
is not optional is wrapped too. Every key of the shape can be listed,
including `""` and `"__proto__"`. Every other key keeps the same schema
instance.

**R5. Static types match the mask form.** For each of the five methods,
the array form's result has the same static type as the mask form with the
same keys: the same `shape` type and the same `z.input` and `z.output`
types. For example, `User.pick(["id", "email"]).shape` has type
`{ id: z.ZodString; email: z.ZodOptional<z.ZodString> }` and its output type
is `{ id: string; email?: string | undefined }`;
`User.partial(["id"]).shape.id` has type `z.ZodOptional<z.ZodString>`;
`User.partial(["email"]).shape.email` has type
`z.ZodOptional<z.ZodOptional<z.ZodString>>`;
`User.exactPartial(["age"]).shape.age` has type
`z.ZodExactOptional<z.ZodNumber>`; on a shape whose `a` is
`z.string().optional()`, `.required(["a"]).shape.a` has type
`z.ZodNonOptional<z.ZodOptional<z.ZodString>>`. An array literal written
inline infers its literal keys without `as const`. For an array whose type
is not a tuple, such as a value of type `("id" | "age")[]`, the static keys
are the whole union of its element type (so `User.pick(keys)` has output
type `{ id: string; age: number }`, whatever the array holds at runtime).
Likewise, for a tuple type with a rest element, such as
`readonly ["id", ...("age" | "name")[]]`, the static keys are all of its
element types (`id`, `age` and `name`).

**R6. Unknown keys are type errors.** Calling `pick`, `omit`, `partial`,
`exactPartial` or `required` with an array that contains any element that
is not a key of the shape is a compile-time type error. This covers an
unknown string in any position (`User.pick(["id", "nope"])`,
`User.pick(["nope", "id"])`, `User.omit(["nope"])`), `undefined`
(`User.omit(["id", undefined])`), a
non-key of another type (`User.pick([1])`) and a symbol that is not a key
of the shape (`User.pick([Symbol("x")])`). Arrays whose elements are all
keys must type-check.

**R7. Unknown keys throw at runtime.** If, despite the types, the array
contains a key that is not in the shape, an `Error` is thrown with the same
message the mask form uses:

```
Unrecognized key: "nope"
```

where `nope` is the offending key. For a symbol key the message uses the
symbol's string form, for example `Unrecognized key: "Symbol(x)"` for
`Symbol("x")`, and for a number element such as `1` it is
`Unrecognized key: "1"`. The key is inserted as is, without escaping: for
the key `a"b` the message is `Unrecognized key: "a"b"`. The error is thrown
no later than the
first parse (`parse`, `safeParse`, ...) of the returned schema or the first
read of its `shape` (throwing already at the call is also acceptable). When
several elements are unknown, the first one in array order is reported:
`User.pick(["x", "id", "y"])` reports `Unrecognized key: "x"`.

**R8. Empty arrays.** `pick([])` returns an object schema with an empty
`shape`, which parses any object to `{}`, and whose output type is
`Record<string, never>` (the output type of `z.object({})`). `omit([])`,
`partial([])`, `exactPartial([])` and `required([])` return object schemas
with the same keys, each mapped to the same schema instance as the
original, and with the original's output type. In particular `partial([])`
makes no key optional, unlike `partial()` with no argument.

**R9. Symbol keys.** A symbol element selects the symbol-keyed property of
the shape: `pick([sym])` keeps only that property (and parsing returns only
that property), `omit([sym])` removes it, `partial([sym])` wraps it in
`z.ZodOptional`, `exactPartial([sym])` wraps it in `z.ZodExactOptional`,
and `required([sym])` wraps it in `z.ZodNonOptional`. Two distinct symbols
are distinct keys even when they have the same description.

**R10. Only elements are keys.** Only the array's elements are keys. The
array's own `length` property and its index positions (`"0"`, `"1"`, ...)
are never treated as keys, and neither are any other own properties of the
array object or their values (for `Object.assign(["name"], { extra: "length" })`
only `name` is a key; neither `extra` nor `length` is). On a shape that itself has keys named `length`
and `"0"`, those keys are selected only when they are listed as elements:
`pick(["name"])` keeps only `name`, `omit(["name"])` keeps `length` and
`"0"`, `pick(["length"])` keeps only `length`, `pick(["0"])` keeps only
`"0"`, `omit(["0"])` removes only `"0"`, and `partial(["name"])`,
`exactPartial(["name"])` and `required(["name"])` leave `length` and `"0"`
unchanged.

**R11. Unknown-key mode is preserved.** The array forms keep the original
object's unknown-key mode, as the mask forms do.
- A strict object (`z.strictObject(...)` or `.strict()`) fails to parse
  input that has keys outside the new shape, including keys that `pick` or
  `omit` removed. The failure has exactly one issue, with code
  `"unrecognized_keys"` and a `keys` array listing those keys.
- A loose object (`z.looseObject(...)`, `.loose()` or `.passthrough()`)
  passes such keys through to the output unchanged, and the output type
  keeps the index signature: `z.looseObject({ a: z.string(), b: z.string() }).pick(["a"])`
  has output type `{ a: string; [k: string]: unknown }`.
- An object with `.catchall(schema)` validates such keys with the catchall
  schema.

**R12. Array read at call time.** The array is read when the method is
called. The method does not modify the array (its elements are not
reordered either), and changing the array
afterwards (assigning an element, pushing, truncating) does not change the
returned schema. Each call reads the array's elements at that time, so
calling a method again with the same array after changing it uses the new
elements.

## Constraints

- The mask-object form of all five methods keeps its current behaviour and
  types, including what it rejects at compile time (a mask with an unknown
  key, or with a value other than `true`). Everything else about these
  methods also stays as it is, including the errors they throw on object
  schemas that contain refinements.
- All existing tests must keep passing. Run the suite from `/app` with
  `pnpm exec vitest run --project zod`; it includes vitest's type checking,
  so type errors count as failures.
- No new dependencies. The code must keep running in browsers (no
  Node-only modules).
- The standalone functions of `zod/mini` need no change. Documentation and
  changelog updates are not required.
