import { expect, expectTypeOf, test } from "vitest";
import * as z from "zod/v4";

const User = z.object({
  id: z.string(),
  name: z.string(),
  age: z.number(),
  email: z.string().optional(),
});

const sortedKeys = (shape: object) => Object.keys(shape).sort();

test("test_r1_pick_array_selects_listed_keys", () => {
  const picked = User.pick(["id", "name"]);
  expect(picked).toBeInstanceOf(z.ZodObject);
  expect(sortedKeys(picked.shape)).toEqual(["id", "name"]);
  expect(picked.shape.id).toBe(User.shape.id);
  expect(picked.shape.name).toBe(User.shape.name);
  expect(picked.parse({ id: "1", name: "Ann", age: 3, email: "a@b.c" })).toEqual({ id: "1", name: "Ann" });
  expect(picked.safeParse({ id: "1" }).success).toBe(false);
});

test("test_r1_pick_readonly_array", () => {
  const keys = ["age", "email"] as const;
  const picked = User.pick(keys);
  expect(sortedKeys(picked.shape)).toEqual(["age", "email"]);
  expect(picked.parse({ id: "1", age: 3 })).toEqual({ age: 3 });
});

test("test_r1_pick_empty_string_and_proto_keys", () => {
  const Odd = z.object({ "": z.string(), ["__proto__"]: z.string(), a: z.string() });
  const blank = Odd.pick([""]);
  expect(Object.keys(blank.shape)).toEqual([""]);
  expect(blank.shape[""]).toBe(Odd.shape[""]);
  const proto = Odd.pick(["__proto__"]);
  expect(Object.keys(proto.shape)).toEqual(["__proto__"]);
});

test("test_r1_prototype_member_names_are_keys", () => {
  const Named = z.object({ hasOwnProperty: z.string(), id: z.string(), name: z.string() });
  const picked = Named.pick(["hasOwnProperty", "id"]);
  expect(sortedKeys(picked.shape)).toEqual(["hasOwnProperty", "id"]);
  expect(picked.shape.hasOwnProperty).toBe(Named.shape.hasOwnProperty);
  expect(sortedKeys(Named.omit(["hasOwnProperty", "id"]).shape)).toEqual(["name"]);
  expect(Named.partial(["hasOwnProperty", "id"]).shape.hasOwnProperty).toBeInstanceOf(z.ZodOptional);
  expect(Named.required(["hasOwnProperty", "id"]).shape.id).toBeInstanceOf(z.ZodNonOptional);
});

test("test_r1_repeated_key_counts_once", () => {
  expect(sortedKeys(User.pick(["id", "id"]).shape)).toEqual(["id"]);
  expect(sortedKeys(User.omit(["id", "id"]).shape)).toEqual(["age", "email", "name"]);
  expect(User.partial(["id", "id"]).shape.id.unwrap()).toBe(User.shape.id);
  expect(User.exactPartial(["id", "id"]).shape.id.unwrap()).toBe(User.shape.id);
  expect(User.required(["email", "email"]).shape.email.unwrap()).toBe(User.shape.email);
});

test("test_r2_omit_array_removes_listed_keys", () => {
  const omitted = User.omit(["age", "email"]);
  expect(omitted).toBeInstanceOf(z.ZodObject);
  expect(sortedKeys(omitted.shape)).toEqual(["id", "name"]);
  expect(omitted.shape.id).toBe(User.shape.id);
  expect(omitted.shape.name).toBe(User.shape.name);
  expect(omitted.parse({ id: "1", name: "Ann", age: 3, email: "a@b.c" })).toEqual({ id: "1", name: "Ann" });
  expect(omitted.safeParse({ id: "1", age: 3 }).success).toBe(false);
});

test("test_r2_omit_readonly_array", () => {
  const keys = ["id"] as const;
  const omitted = User.omit(keys);
  expect(sortedKeys(omitted.shape)).toEqual(["age", "email", "name"]);
  expect(omitted.parse({ id: "1", name: "Ann", age: 3 })).toEqual({ name: "Ann", age: 3 });
});

test("test_r2_omit_empty_string_and_proto_keys", () => {
  const Odd = z.object({ "": z.string(), ["__proto__"]: z.string(), a: z.string() });
  expect(sortedKeys(Odd.omit([""]).shape)).toEqual(["__proto__", "a"]);
  expect(sortedKeys(Odd.omit(["__proto__"]).shape)).toEqual(["", "a"]);
});

test("test_r2_omit_empty_array_returns_new_schema", () => {
  const omitted = User.omit([]);
  expect(omitted).toBeInstanceOf(z.ZodObject);
  expect(omitted).not.toBe(User);
  expect(sortedKeys(omitted.shape)).toEqual(["age", "email", "id", "name"]);
});

test("test_r2_omit_keeps_unlisted_symbol_keys", () => {
  const tag = Symbol("tag");
  const Tagged = z.object({ [tag]: z.string(), id: z.string(), name: z.string() });
  const omitted = Tagged.omit(["id"]);
  expect(Reflect.ownKeys(omitted.shape)).toEqual(["name", tag]);
  expect(omitted.shape[tag]).toBe(Tagged.shape[tag]);
  expect(omitted.parse({ [tag]: "t", id: "1", name: "n" })[tag]).toBe("t");
});

test("test_r3_partial_array_makes_listed_keys_optional", () => {
  const partial = User.partial(["id", "age"]);
  expect(partial).toBeInstanceOf(z.ZodObject);
  expect(sortedKeys(partial.shape)).toEqual(["age", "email", "id", "name"]);
  expect(partial.shape.id).toBeInstanceOf(z.ZodOptional);
  expect(partial.shape.id.unwrap()).toBe(User.shape.id);
  expect(partial.shape.age).toBeInstanceOf(z.ZodOptional);
  expect(partial.shape.age.unwrap()).toBe(User.shape.age);
  expect(partial.shape.name).toBe(User.shape.name);
  expect(partial.shape.email).toBe(User.shape.email);
  expect(partial.parse({ name: "Ann" })).toEqual({ name: "Ann" });
  expect(partial.safeParse({ id: "1", age: 3 }).success).toBe(false);

  const alreadyOptional = User.partial(["email"]).shape.email;
  expect(alreadyOptional).toBeInstanceOf(z.ZodOptional);
  expect(alreadyOptional).not.toBe(User.shape.email);
  expect(alreadyOptional.unwrap()).toBe(User.shape.email);
});

test("test_r3_exact_partial_array", () => {
  const partial = User.exactPartial(["age"]);
  expect(partial.shape.age).toBeInstanceOf(z.ZodExactOptional);
  expect(partial.shape.age.unwrap()).toBe(User.shape.age);
  expect(partial.shape.id).toBe(User.shape.id);

  const alreadyOptional = User.exactPartial(["email"]).shape.email;
  expect(alreadyOptional).toBeInstanceOf(z.ZodExactOptional);
  expect(alreadyOptional.unwrap()).toBe(User.shape.email);
  expect(partial.parse({ id: "1", name: "Ann" })).toEqual({ id: "1", name: "Ann" });
  expect(partial.safeParse({ id: "1", name: "Ann", age: undefined }).success).toBe(false);
  expect(partial.safeParse({ name: "Ann" }).success).toBe(false);
});

test("test_r3_partial_readonly_array", () => {
  const keys = ["id", "age"] as const;
  const partial = User.partial(keys);
  expect(partial.shape.id).toBeInstanceOf(z.ZodOptional);
  expect(partial.shape.age.unwrap()).toBe(User.shape.age);
  expect(partial.shape.name).toBe(User.shape.name);
  expectTypeOf(partial.shape.id).toEqualTypeOf<z.ZodOptional<z.ZodString>>();

  const exact = User.exactPartial(keys);
  expect(exact.shape.age).toBeInstanceOf(z.ZodExactOptional);
  expect(exact.shape.name).toBe(User.shape.name);
  expectTypeOf(exact.shape.age).toEqualTypeOf<z.ZodExactOptional<z.ZodNumber>>();
});

test("test_r3_partial_empty_string_and_proto_keys", () => {
  const Odd = z.object({ "": z.string(), ["__proto__"]: z.string(), a: z.string() });
  for (const key of ["", "__proto__"] as const) {
    const partial = Odd.partial([key]);
    expect(partial.shape[key]).toBeInstanceOf(z.ZodOptional);
    expect(partial.shape[key].unwrap()).toBe(Odd.shape[key]);
    expect(partial.shape.a).toBe(Odd.shape.a);
    const exact = Odd.exactPartial([key]);
    expect(exact.shape[key]).toBeInstanceOf(z.ZodExactOptional);
    expect(exact.shape[key].unwrap()).toBe(Odd.shape[key]);
    expect(exact.shape.a).toBe(Odd.shape.a);
  }
});

test("test_r4_required_empty_string_and_proto_keys", () => {
  const Odd = z.object({ "": z.string().optional(), ["__proto__"]: z.string().optional(), a: z.string().optional() });
  for (const key of ["", "__proto__"] as const) {
    const required = Odd.required([key]);
    expect(required.shape[key]).toBeInstanceOf(z.ZodNonOptional);
    expect(required.shape[key].unwrap()).toBe(Odd.shape[key]);
    expect(required.shape.a).toBe(Odd.shape.a);
  }
});

test("test_r4_required_array_makes_listed_keys_required", () => {
  const Opt = z.object({ a: z.string().optional(), b: z.number().optional(), c: z.string() });
  const required = Opt.required(["a"]);
  expect(required).toBeInstanceOf(z.ZodObject);
  expect(sortedKeys(required.shape)).toEqual(["a", "b", "c"]);
  expect(required.shape.a).toBeInstanceOf(z.ZodNonOptional);
  expect(required.shape.a.unwrap()).toBe(Opt.shape.a);
  expect(required.shape.b).toBe(Opt.shape.b);
  expect(required.shape.c).toBe(Opt.shape.c);
  expect(required.parse({ a: "x", c: "y" })).toEqual({ a: "x", c: "y" });
  expect(required.safeParse({ c: "y" }).success).toBe(false);

  const notOptional = Opt.required(["c"]).shape.c;
  expect(notOptional).toBeInstanceOf(z.ZodNonOptional);
  expect(notOptional.unwrap()).toBe(Opt.shape.c);
});

test("test_r4_required_readonly_array", () => {
  const Opt = z.object({ a: z.string().optional(), b: z.number().optional(), c: z.string() });
  const keys = ["b", "a"] as const;
  const required = Opt.required(keys);
  expect(required.shape.a).toBeInstanceOf(z.ZodNonOptional);
  expect(required.shape.b.unwrap()).toBe(Opt.shape.b);
  expect(required.shape.c).toBe(Opt.shape.c);
  expectTypeOf(required.shape.b).toEqualTypeOf<z.ZodNonOptional<z.ZodOptional<z.ZodNumber>>>();
});

test("test_r5_pick_types", () => {
  const picked = User.pick(["id", "email"]);
  expectTypeOf<z.output<typeof picked>>().toEqualTypeOf<{ id: string; email?: string | undefined }>();
  expectTypeOf<z.input<typeof picked>>().toEqualTypeOf<{ id: string; email?: string | undefined }>();
  expectTypeOf(picked.shape).toEqualTypeOf<{ id: z.ZodString; email: z.ZodOptional<z.ZodString> }>();

  const viaMask = User.pick({ id: true, email: true });
  expectTypeOf<z.output<typeof picked>>().toEqualTypeOf<z.output<typeof viaMask>>();
  expect(sortedKeys(picked.shape)).toEqual(sortedKeys(viaMask.shape));
});

test("test_r5_omit_types", () => {
  const omitted = User.omit(["id", "email"]);
  expectTypeOf<z.output<typeof omitted>>().toEqualTypeOf<{ name: string; age: number }>();
  expectTypeOf(omitted.shape).toEqualTypeOf<{ name: z.ZodString; age: z.ZodNumber }>();

  const viaMask = User.omit({ id: true, email: true });
  expectTypeOf<z.output<typeof omitted>>().toEqualTypeOf<z.output<typeof viaMask>>();
  expect(sortedKeys(omitted.shape)).toEqual(sortedKeys(viaMask.shape));
});

test("test_r5_partial_types", () => {
  const partial = User.partial(["id", "age"]);
  expectTypeOf<z.output<typeof partial>>().toEqualTypeOf<{
    id?: string | undefined;
    name: string;
    age?: number | undefined;
    email?: string | undefined;
  }>();
  expectTypeOf(partial.shape.id).toEqualTypeOf<z.ZodOptional<z.ZodString>>();
  expectTypeOf(partial.shape.name).toEqualTypeOf<z.ZodString>();

  const viaMask = User.partial({ id: true, age: true });
  expectTypeOf<z.output<typeof partial>>().toEqualTypeOf<z.output<typeof viaMask>>();

  const exact = User.exactPartial(["age"]);
  expectTypeOf(exact.shape.age).toEqualTypeOf<z.ZodExactOptional<z.ZodNumber>>();
  const exactViaMask = User.exactPartial({ age: true });
  expectTypeOf<z.output<typeof exact>>().toEqualTypeOf<z.output<typeof exactViaMask>>();
  expect(exact.shape.age).toBeInstanceOf(z.ZodExactOptional);

  const exactTwo = User.exactPartial(["id", "age"]);
  expectTypeOf(exactTwo.shape.id).toEqualTypeOf<z.ZodExactOptional<z.ZodString>>();
  expectTypeOf(exactTwo.shape.age).toEqualTypeOf<z.ZodExactOptional<z.ZodNumber>>();
  const exactTwoViaMask = User.exactPartial({ id: true, age: true });
  expectTypeOf<z.output<typeof exactTwo>>().toEqualTypeOf<z.output<typeof exactTwoViaMask>>();

  expectTypeOf(User.partial(["email"]).shape.email).toEqualTypeOf<z.ZodOptional<z.ZodOptional<z.ZodString>>>();
  expectTypeOf(User.exactPartial(["email"]).shape.email).toEqualTypeOf<z.ZodExactOptional<z.ZodOptional<z.ZodString>>>();
});

test("test_r5_required_types", () => {
  const Opt = z.object({ a: z.string().optional(), b: z.number().optional(), c: z.string() });
  const required = Opt.required(["a"]);
  expectTypeOf<z.output<typeof required>>().toEqualTypeOf<{ a: string; b?: number | undefined; c: string }>();
  expectTypeOf(required.shape.a).toEqualTypeOf<z.ZodNonOptional<z.ZodOptional<z.ZodString>>>();

  const viaMask = Opt.required({ a: true });
  expectTypeOf<z.output<typeof required>>().toEqualTypeOf<z.output<typeof viaMask>>();
  expect(required.shape.a).toBeInstanceOf(z.ZodNonOptional);

  const both = Opt.required(["a", "b"]);
  expectTypeOf(both.shape.b).toEqualTypeOf<z.ZodNonOptional<z.ZodOptional<z.ZodNumber>>>();
  expectTypeOf<z.output<typeof both>>().toEqualTypeOf<{ a: string; b: number; c: string }>();
  const bothViaMask = Opt.required({ a: true, b: true });
  expectTypeOf<z.output<typeof both>>().toEqualTypeOf<z.output<typeof bothViaMask>>();
});

test("test_r5_typed_array_uses_element_union", () => {
  const tuple = ["name"] as const;
  const fromTuple = User.pick(tuple);
  expectTypeOf<z.output<typeof fromTuple>>().toEqualTypeOf<{ name: string }>();

  const keys: ("id" | "age")[] = ["id"];
  const picked = User.pick(keys);
  expectTypeOf<z.output<typeof picked>>().toEqualTypeOf<{ id: string; age: number }>();
  const omitted = User.omit(keys);
  expectTypeOf<z.output<typeof omitted>>().toEqualTypeOf<{ name: string; email?: string | undefined }>();

  expect(sortedKeys(picked.shape)).toEqual(["id"]);
  expect(sortedKeys(omitted.shape)).toEqual(["age", "email", "name"]);

  const partial = User.partial(keys);
  expectTypeOf<z.output<typeof partial>>().toEqualTypeOf<{
    id?: string | undefined;
    name: string;
    age?: number | undefined;
    email?: string | undefined;
  }>();
  const exact = User.exactPartial(keys);
  expectTypeOf(exact.shape.id).toEqualTypeOf<z.ZodExactOptional<z.ZodString>>();
  expectTypeOf(exact.shape.age).toEqualTypeOf<z.ZodExactOptional<z.ZodNumber>>();

  const requiredKeys: ("id" | "email")[] = ["email"];
  const required = User.required(requiredKeys);
  expectTypeOf(required.shape.id).toEqualTypeOf<z.ZodNonOptional<z.ZodString>>();
  expectTypeOf(required.shape.email).toEqualTypeOf<z.ZodNonOptional<z.ZodOptional<z.ZodString>>>();
  expectTypeOf<z.output<typeof required>>().toEqualTypeOf<{ id: string; name: string; age: number; email: string }>();
  expect(partial.shape.id).toBeInstanceOf(z.ZodOptional);
  expect(required.shape.email).toBeInstanceOf(z.ZodNonOptional);
});

test("test_r5_rest_tuple_uses_all_element_types", () => {
  const keys: readonly ["id", ...("age" | "name")[]] = ["id", "age"];
  const picked = User.pick(keys);
  expectTypeOf<z.output<typeof picked>>().toEqualTypeOf<{ id: string; age: number; name: string }>();
  const omitted = User.omit(keys);
  expectTypeOf<z.output<typeof omitted>>().toEqualTypeOf<{ email?: string | undefined }>();
  const partial = User.partial(keys);
  const partialViaMask = User.partial({ id: true, age: true, name: true });
  expectTypeOf(partial.shape.name).toEqualTypeOf<z.ZodOptional<z.ZodString>>();
  expectTypeOf<z.output<typeof partial>>().toEqualTypeOf<z.output<typeof partialViaMask>>();
  const exact = User.exactPartial(keys);
  expectTypeOf(exact.shape.name).toEqualTypeOf<z.ZodExactOptional<z.ZodString>>();
  const required = User.required(keys);
  expectTypeOf(required.shape.name).toEqualTypeOf<z.ZodNonOptional<z.ZodString>>();
  expectTypeOf(required.shape.age).toEqualTypeOf<z.ZodNonOptional<z.ZodNumber>>();

  expect(sortedKeys(picked.shape)).toEqual(["age", "id"]);
  expect(partial.shape.name).toBe(User.shape.name);
});

test("test_r6_unknown_key_is_type_error", () => {
  const picked = User.pick(["id"]);
  const omitted = User.omit(["id", "name", "age"]);
  const partial = User.partial(["id"]);
  const required = User.required(["email"]);
  expectTypeOf<z.output<typeof picked>>().toEqualTypeOf<{ id: string }>();
  expectTypeOf<z.output<typeof omitted>>().toEqualTypeOf<{ email?: string | undefined }>();
  expectTypeOf(partial.shape.id).toEqualTypeOf<z.ZodOptional<z.ZodString>>();
  expectTypeOf(required.shape.email).toEqualTypeOf<z.ZodNonOptional<z.ZodOptional<z.ZodString>>>();

  // never called: only the type checker reads these
  const typeOnly = () => {
    // @ts-expect-error not a key of the shape
    User.pick(["id", "nope"]);
    // @ts-expect-error not a key of the shape
    User.omit(["nope"]);
    // @ts-expect-error not a key of the shape
    User.partial(["nope"]);
    // @ts-expect-error not a key of the shape
    User.exactPartial(["id", "nope"]);
    // @ts-expect-error not a key of the shape
    User.required(["nope"]);
    // @ts-expect-error elements must be keys
    User.pick([1]);
    // @ts-expect-error not a key of the shape
    User.omit(["id", "nope"]);
    // @ts-expect-error elements must be keys
    User.omit([1]);
    // @ts-expect-error not a key of the shape
    User.partial(["id", "nope"]);
    // @ts-expect-error elements must be keys
    User.partial([1]);
    // @ts-expect-error elements must be keys
    User.exactPartial([1]);
    // @ts-expect-error not a key of the shape
    User.required(["email", "nope"]);
    // @ts-expect-error elements must be keys
    User.required([1]);
    // @ts-expect-error not a key of the shape
    User.pick([Symbol("x")]);
    // @ts-expect-error not a key of the shape
    User.omit([Symbol("x")]);
    // @ts-expect-error not a key of the shape
    User.partial([Symbol("x")]);
    // @ts-expect-error not a key of the shape
    User.exactPartial([Symbol("x")]);
    // @ts-expect-error not a key of the shape
    User.required([Symbol("x")]);
    // @ts-expect-error not a key of the shape
    User.pick(["nope", "id"]);
    // @ts-expect-error not a key of the shape
    User.omit(["nope", "id"]);
    // @ts-expect-error not a key of the shape
    User.partial(["nope", "id"]);
    // @ts-expect-error not a key of the shape
    User.exactPartial(["nope", "id"]);
    // @ts-expect-error not a key of the shape
    User.required(["nope", "email"]);
    // @ts-expect-error undefined is not a key
    User.pick(["id", undefined]);
    // @ts-expect-error undefined is not a key
    User.omit(["id", undefined]);
    // @ts-expect-error undefined is not a key
    User.partial(["id", undefined]);
    // @ts-expect-error undefined is not a key
    User.exactPartial(["id", undefined]);
    // @ts-expect-error undefined is not a key
    User.required(["email", undefined]);
  };
  expect(typeof typeOnly).toBe("function");
});

test("test_r7_unknown_key_runtime_error", () => {
  const failures: string[] = [];
  const expectMessage = (label: string, fn: () => unknown, message: string) => {
    try {
      fn();
      failures.push(`${label}: did not throw`);
    } catch (err) {
      const actual = (err as Error).message;
      if (actual !== message) failures.push(`${label}: threw ${JSON.stringify(actual)}`);
    }
  };

  // @ts-expect-error not a key of the shape
  expectMessage("pick then parse", () => User.pick(["id", "nope"]).safeParse({}), 'Unrecognized key: "nope"');
  // @ts-expect-error not a key of the shape
  expectMessage("pick then shape", () => User.pick(["nope"]).shape, 'Unrecognized key: "nope"');
  // @ts-expect-error not a key of the shape
  expectMessage("omit then parse", () => User.omit(["id", "nope"]).safeParse({}), 'Unrecognized key: "nope"');
  // @ts-expect-error not a key of the shape
  expectMessage("omit then shape", () => User.omit(["nope"]).shape, 'Unrecognized key: "nope"');
  // @ts-expect-error not a key of the shape
  expectMessage("partial then shape", () => User.partial(["nope"]).shape, 'Unrecognized key: "nope"');
  // @ts-expect-error not a key of the shape
  expectMessage("exactPartial then parse", () => User.exactPartial(["nope"]).safeParse({}), 'Unrecognized key: "nope"');
  // @ts-expect-error not a key of the shape
  expectMessage("required then parse", () => User.required(["id", "nope"]).safeParse({}), 'Unrecognized key: "nope"');
  // @ts-expect-error not a key of the shape
  expectMessage("pick first unknown", () => User.pick(["x", "id", "y"]).shape, 'Unrecognized key: "x"');
  // @ts-expect-error not a key of the shape
  expectMessage("omit first unknown", () => User.omit(["y", "name", "x"]).shape, 'Unrecognized key: "y"');
  // @ts-expect-error not a key of the shape
  expectMessage("partial first unknown", () => User.partial(["x", "id", "y"]).shape, 'Unrecognized key: "x"');
  // @ts-expect-error not a key of the shape
  expectMessage("exactPartial first unknown", () => User.exactPartial(["x", "id", "y"]).shape, 'Unrecognized key: "x"');
  // @ts-expect-error not a key of the shape
  expectMessage("required first unknown", () => User.required(["x", "id", "y"]).shape, 'Unrecognized key: "x"');
  // @ts-expect-error not a key of the shape
  expectMessage("pick unknown symbol", () => User.pick([Symbol("x")]).shape, 'Unrecognized key: "Symbol(x)"');
  // @ts-expect-error not a key of the shape
  expectMessage("omit unknown symbol", () => User.omit([Symbol("x")]).shape, 'Unrecognized key: "Symbol(x)"');
  // @ts-expect-error not a key of the shape
  expectMessage("partial unknown symbol", () => User.partial([Symbol("x")]).shape, 'Unrecognized key: "Symbol(x)"');
  // @ts-expect-error not a key of the shape
  expectMessage("required unknown symbol", () => User.required([Symbol("x")]).shape, 'Unrecognized key: "Symbol(x)"');
  // @ts-expect-error elements must be keys
  expectMessage("pick number", () => User.pick([1]).shape, 'Unrecognized key: "1"');
  // @ts-expect-error elements must be keys
  expectMessage("omit number", () => User.omit([1]).shape, 'Unrecognized key: "1"');
  // @ts-expect-error elements must be keys
  expectMessage("partial number", () => User.partial([1]).shape, 'Unrecognized key: "1"');
  // @ts-expect-error elements must be keys
  expectMessage("exactPartial number", () => User.exactPartial([1]).shape, 'Unrecognized key: "1"');
  // @ts-expect-error elements must be keys
  expectMessage("required number", () => User.required([1]).shape, 'Unrecognized key: "1"');
  // @ts-expect-error not a key of the shape
  expectMessage("pick quote", () => User.pick(['a"b']).shape, 'Unrecognized key: "a"b"');
  // @ts-expect-error not a key of the shape
  expectMessage("pick backslash", () => User.pick(["a\\b"]).shape, 'Unrecognized key: "a\\b"');
  // @ts-expect-error not a key of the shape
  expectMessage("omit quote", () => User.omit(['a"b']).shape, 'Unrecognized key: "a"b"');

  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r8_pick_empty_array", () => {
  const picked = User.pick([]);
  expect(Object.keys(picked.shape)).toEqual([]);
  expect(picked.parse({ id: "1", age: 3 })).toEqual({});
  expectTypeOf<z.output<typeof picked>>().toEqualTypeOf<Record<string, never>>();
});

test("test_r8_omit_empty_array", () => {
  const omitted = User.omit([]);
  expect(sortedKeys(omitted.shape)).toEqual(["age", "email", "id", "name"]);
  expect(omitted.parse({ id: "1", name: "Ann", age: 3, extra: true })).toEqual({ id: "1", name: "Ann", age: 3 });
  expect(omitted.safeParse({ name: "Ann", age: 3 }).success).toBe(false);
  expectTypeOf<z.output<typeof omitted>>().toEqualTypeOf<z.output<typeof User>>();
});

test("test_r8_partial_and_required_empty_array", () => {
  const partial = User.partial([]);
  const exact = User.exactPartial([]);
  const required = User.required([]);
  const failures: string[] = [];
  for (const key of ["id", "name", "age", "email"] as const) {
    if (partial.shape[key] !== User.shape[key]) failures.push(`partial changed ${key}`);
    if (exact.shape[key] !== User.shape[key]) failures.push(`exactPartial changed ${key}`);
    if (required.shape[key] !== User.shape[key]) failures.push(`required changed ${key}`);
  }
  expect(failures, failures.join("\n")).toEqual([]);
  expect(partial.safeParse({}).success).toBe(false);
  expect(exact.safeParse({}).success).toBe(false);
  expect(required.parse({ id: "1", name: "Ann", age: 3 })).toEqual({ id: "1", name: "Ann", age: 3 });
  expectTypeOf<z.output<typeof partial>>().toEqualTypeOf<z.output<typeof User>>();
  expectTypeOf<z.output<typeof exact>>().toEqualTypeOf<z.output<typeof User>>();
  expectTypeOf<z.output<typeof required>>().toEqualTypeOf<z.output<typeof User>>();
});

test("test_r9_symbol_keys", () => {
  const tag = Symbol("tag");
  const Tagged = z.object({ [tag]: z.string(), id: z.string() });

  const picked = Tagged.pick([tag]);
  expect(Reflect.ownKeys(picked.shape)).toEqual([tag]);
  expect(picked.shape[tag]).toBe(Tagged.shape[tag]);
  const parsed = picked.parse({ [tag]: "t", id: "1" });
  expect(Reflect.ownKeys(parsed)).toEqual([tag]);
  expect(parsed[tag]).toBe("t");

  const omitted = Tagged.omit([tag]);
  expect(Reflect.ownKeys(omitted.shape)).toEqual(["id"]);
  expect(Reflect.ownKeys(omitted.parse({ [tag]: "t", id: "1" }))).toEqual(["id"]);

  const partial = Tagged.partial([tag]);
  expect(partial.shape[tag]).toBeInstanceOf(z.ZodOptional);
  expect(partial.shape.id).toBe(Tagged.shape.id);

  const exact = Tagged.exactPartial([tag]);
  expect(exact.shape[tag]).toBeInstanceOf(z.ZodExactOptional);
  expect(exact.shape.id).toBe(Tagged.shape.id);

  const required = Tagged.required([tag]);
  expect(required.shape[tag]).toBeInstanceOf(z.ZodNonOptional);
  expect(required.shape[tag].unwrap()).toBe(Tagged.shape[tag]);
  expect(required.shape.id).toBe(Tagged.shape.id);
});

test("test_r9_symbols_with_same_description_are_distinct", () => {
  const first = Symbol("tag");
  const second = Symbol("tag");
  const Tagged = z.object({ [first]: z.string(), [second]: z.number(), id: z.string() });

  const picked = Tagged.pick([first, second]);
  expect(Reflect.ownKeys(picked.shape)).toHaveLength(2);
  expect(picked.shape[first]).toBe(Tagged.shape[first]);
  expect(picked.shape[second]).toBe(Tagged.shape[second]);
  expect(Reflect.ownKeys(Tagged.omit([first, second]).shape)).toEqual(["id"]);

  const partial = Tagged.partial([first, second]);
  expect(partial.shape[first]).toBeInstanceOf(z.ZodOptional);
  expect(partial.shape[second]).toBeInstanceOf(z.ZodOptional);
  const exact = Tagged.exactPartial([first, second]);
  expect(exact.shape[first]).toBeInstanceOf(z.ZodExactOptional);
  expect(exact.shape[second]).toBeInstanceOf(z.ZodExactOptional);
  const required = Tagged.required([first, second]);
  expect(required.shape[first]).toBeInstanceOf(z.ZodNonOptional);
  expect(required.shape[second]).toBeInstanceOf(z.ZodNonOptional);
});

test("test_r10_index_like_elements_are_keys", () => {
  const Odd = z.object({ length: z.number(), "0": z.boolean(), name: z.string() });
  expect(sortedKeys(Odd.pick(["0"]).shape)).toEqual(["0"]);
  expect(sortedKeys(Odd.omit(["0"]).shape)).toEqual(["length", "name"]);
  expect(Odd.partial(["0"]).shape["0"]).toBeInstanceOf(z.ZodOptional);
  expect(Odd.exactPartial(["0"]).shape["0"]).toBeInstanceOf(z.ZodExactOptional);
  expect(Odd.required(["0"]).shape["0"]).toBeInstanceOf(z.ZodNonOptional);
});

test("test_r10_only_elements_are_keys", () => {
  const Odd = z.object({ length: z.number(), "0": z.boolean(), name: z.string() });

  const picked = Odd.pick(["name"]);
  expect(sortedKeys(picked.shape)).toEqual(["name"]);
  expect(picked.parse({ length: 1, "0": true, name: "n" })).toEqual({ name: "n" });

  const omitted = Odd.omit(["name"]);
  expect(sortedKeys(omitted.shape)).toEqual(["0", "length"]);

  const lengthOnly = Odd.pick(["length"]);
  expect(sortedKeys(lengthOnly.shape)).toEqual(["length"]);

  const partial = Odd.partial(["name"]);
  expect(partial.shape.length).toBe(Odd.shape.length);
  expect(partial.shape["0"]).toBe(Odd.shape["0"]);
  expect(partial.shape.name).toBeInstanceOf(z.ZodOptional);

  const exact = Odd.exactPartial(["name"]);
  expect(exact.shape.length).toBe(Odd.shape.length);
  expect(exact.shape["0"]).toBe(Odd.shape["0"]);
  expect(exact.shape.name).toBeInstanceOf(z.ZodExactOptional);

  const required = Odd.required(["name"]);
  expect(required.shape.length).toBe(Odd.shape.length);
  expect(required.shape["0"]).toBe(Odd.shape["0"]);
  expect(required.shape.name).toBeInstanceOf(z.ZodNonOptional);

  // a named own property is not an element
  const withExtra = Object.assign(["name"] as "name"[], { extra: "length" });
  expect(sortedKeys(Odd.pick(withExtra).shape)).toEqual(["name"]);
  expect(sortedKeys(Odd.omit(withExtra).shape)).toEqual(["0", "length"]);
  expect(Odd.partial(withExtra).shape.length).toBe(Odd.shape.length);
  expect(Odd.exactPartial(withExtra).shape.length).toBe(Odd.shape.length);
  expect(Odd.required(withExtra).shape.length).toBe(Odd.shape.length);
});

test("test_r11_strict_mode_preserved", () => {
  const Strict = z.strictObject({ a: z.string(), b: z.string(), c: z.string() });

  const picked = Strict.pick(["a"]);
  const r1 = picked.safeParse({ a: "x", b: "y" });
  expect(r1.success).toBe(false);
  expect(r1.error?.issues).toEqual([expect.objectContaining({ code: "unrecognized_keys", keys: ["b"] })]);
  expect(picked.parse({ a: "x" })).toEqual({ a: "x" });

  const omitted = Strict.omit(["c"]);
  const r2 = omitted.safeParse({ a: "x", b: "y", c: "z" });
  expect(r2.success).toBe(false);
  expect(r2.error?.issues).toEqual([expect.objectContaining({ code: "unrecognized_keys", keys: ["c"] })]);

  const partial = Strict.partial(["a"]);
  const r3 = partial.safeParse({ b: "y", c: "z", d: 1 });
  expect(r3.success).toBe(false);
  expect(r3.error?.issues).toEqual([expect.objectContaining({ code: "unrecognized_keys", keys: ["d"] })]);

  const exact = Strict.exactPartial(["a"]);
  const r4 = exact.safeParse({ b: "y", c: "z", d: 1 });
  expect(r4.success).toBe(false);
  expect(r4.error?.issues).toEqual([expect.objectContaining({ code: "unrecognized_keys", keys: ["d"] })]);

  const required = Strict.required(["a"]);
  const r5 = required.safeParse({ a: "x", b: "y", c: "z", d: 1 });
  expect(r5.success).toBe(false);
  expect(r5.error?.issues).toEqual([expect.objectContaining({ code: "unrecognized_keys", keys: ["d"] })]);
});

test("test_r11_loose_mode_preserved", () => {
  const Loose = z.looseObject({ a: z.string(), b: z.string() });

  const picked = Loose.pick(["a"]);
  expect(picked.parse({ a: "x", b: "y", z: 1 })).toEqual({ a: "x", b: "y", z: 1 });
  expectTypeOf<z.output<typeof picked>>().toEqualTypeOf<{ a: string; [k: string]: unknown }>();

  const omitted = Loose.omit(["a"]);
  expect(omitted.parse({ a: 5, b: "y" })).toEqual({ a: 5, b: "y" });
  expectTypeOf<z.output<typeof omitted>>().toEqualTypeOf<{ b: string; [k: string]: unknown }>();

  const partial = Loose.partial(["a"]);
  expect(partial.parse({ b: "y", z: 1 })).toEqual({ b: "y", z: 1 });
  expectTypeOf<z.output<typeof partial>>().toEqualTypeOf<{ a?: string | undefined; b: string; [k: string]: unknown }>();
  const partialViaMask = Loose.partial({ a: true });
  expectTypeOf<z.output<typeof partial>>().toEqualTypeOf<z.output<typeof partialViaMask>>();

  const exact = Loose.exactPartial(["a"]);
  expect(exact.parse({ b: "y", z: 1 })).toEqual({ b: "y", z: 1 });
  const exactViaMask = Loose.exactPartial({ a: true });
  expectTypeOf<z.output<typeof exact>>().toEqualTypeOf<z.output<typeof exactViaMask>>();

  const required = Loose.required(["a"]);
  expect(required.parse({ a: "x", b: "y", z: 1 })).toEqual({ a: "x", b: "y", z: 1 });
  expectTypeOf<z.output<typeof required>>().toEqualTypeOf<{ a: string; b: string; [k: string]: unknown }>();
});

test("test_r11_catchall_preserved", () => {
  const WithCatchall = z.object({ a: z.string(), b: z.string() }).catchall(z.number());

  const picked = WithCatchall.pick(["a"]);
  expect(picked.parse({ a: "x", b: 2 })).toEqual({ a: "x", b: 2 });
  expect(picked.safeParse({ a: "x", b: "y" }).success).toBe(false);

  const omitted = WithCatchall.omit(["b"]);
  expect(omitted.safeParse({ a: "x", b: "y" }).success).toBe(false);
  expect(omitted.parse({ a: "x", b: 2 })).toEqual({ a: "x", b: 2 });

  const partial = WithCatchall.partial(["a"]);
  expect(partial.safeParse({ b: "y", c: "z" }).success).toBe(false);
  expect(partial.parse({ b: "y", c: 3 })).toEqual({ b: "y", c: 3 });

  const exact = WithCatchall.exactPartial(["a"]);
  expect(exact.safeParse({ b: "y", c: "z" }).success).toBe(false);
  expect(exact.parse({ b: "y", c: 3 })).toEqual({ b: "y", c: 3 });

  const required = WithCatchall.required(["a"]);
  expect(required.safeParse({ a: "x", b: "y", c: "z" }).success).toBe(false);
  expect(required.parse({ a: "x", b: "y", c: 3 })).toEqual({ a: "x", b: "y", c: 3 });
});

test("test_r12_array_read_at_call_time", () => {
  const pickKeys: ("id" | "name" | "age")[] = ["name", "id"];
  const picked = User.pick(pickKeys);
  expect(pickKeys).toEqual(["name", "id"]);
  pickKeys[0] = "age";
  pickKeys.push("age");
  expect(sortedKeys(picked.shape)).toEqual(["id", "name"]);
  expect(picked.parse({ id: "1", name: "Ann", age: 3 })).toEqual({ id: "1", name: "Ann" });

  const omitKeys: ("id" | "name" | "age")[] = ["name", "id"];
  const omitted = User.omit(omitKeys);
  expect(omitKeys).toEqual(["name", "id"]);
  omitKeys.length = 0;
  omitKeys.push("age");
  expect(sortedKeys(omitted.shape)).toEqual(["age", "email"]);

  const partialKeys: ("id" | "name" | "age")[] = ["name", "id"];
  const partial = User.partial(partialKeys);
  expect(partialKeys).toEqual(["name", "id"]);
  partialKeys[0] = "age";
  expect(partial.shape.id).toBeInstanceOf(z.ZodOptional);
  expect(partial.shape.name).toBeInstanceOf(z.ZodOptional);
  expect(partial.shape.age).toBe(User.shape.age);

  const exactKeys: ("id" | "name" | "age")[] = ["name", "id"];
  const exact = User.exactPartial(exactKeys);
  expect(exactKeys).toEqual(["name", "id"]);
  exactKeys[0] = "age";
  expect(exact.shape.id).toBeInstanceOf(z.ZodExactOptional);
  expect(exact.shape.name).toBeInstanceOf(z.ZodExactOptional);
  expect(exact.shape.age).toBe(User.shape.age);

  const requiredKeys: ("id" | "email" | "age")[] = ["email", "id"];
  const required = User.required(requiredKeys);
  expect(requiredKeys).toEqual(["email", "id"]);
  requiredKeys[0] = "age";
  expect(required.shape.email).toBeInstanceOf(z.ZodNonOptional);
  expect(required.shape.id).toBeInstanceOf(z.ZodNonOptional);
  expect(required.shape.age).toBe(User.shape.age);
  expect(required.parse({ id: "1", name: "Ann", age: 3, email: "e" })).toEqual({ id: "1", name: "Ann", age: 3, email: "e" });
});

test("test_r12_array_left_intact_and_read_on_each_call", () => {
  const keys: ("id" | "name" | "age")[] = ["id", "name", "id"];
  expect(sortedKeys(User.pick(keys).shape)).toEqual(["id", "name"]);
  expect(sortedKeys(User.omit(keys).shape)).toEqual(["age", "email"]);
  expect(User.partial(keys).shape.age).toBe(User.shape.age);
  expect(User.exactPartial(keys).shape.age).toBe(User.shape.age);
  expect(User.required(keys).shape.age).toBe(User.shape.age);
  expect(keys).toEqual(["id", "name", "id"]);

  keys.push("age");
  expect(sortedKeys(User.pick(keys).shape)).toEqual(["age", "id", "name"]);
  expect(sortedKeys(User.omit(keys).shape)).toEqual(["email"]);
  expect(User.partial(keys).shape.age).toBeInstanceOf(z.ZodOptional);
  expect(User.exactPartial(keys).shape.age).toBeInstanceOf(z.ZodExactOptional);
  expect(User.required(keys).shape.age).toBeInstanceOf(z.ZodNonOptional);
});
