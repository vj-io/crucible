import { expect, expectTypeOf, test } from "vitest";
import * as z from "zod/v4";

/** one custom issue per path, with messages "m0", "m1", ... in order */
const errorAt = (...paths: PropertyKey[][]) =>
  new z.ZodError(paths.map((path, i) => ({ code: "custom" as const, message: `m${i}`, path, input: null })));

const STR = "Invalid input: expected string, received number";

test("test_r1_keys_by_whole_path", () => {
  const schema = z.object({
    name: z.string(),
    address: z.object({ street: z.string(), zip: z.object({ code: z.string() }) }),
  });
  const error = schema.safeParse({ name: 1, address: { street: 2, zip: { code: 3 } } }).error!;
  const result = z.flattenError(error, { fullPath: true });
  expect(result).toEqual({
    formErrors: [],
    fieldErrors: { name: [STR], "address.street": [STR], "address.zip.code": [STR] },
  });
  expect(z.core.flattenError(error, { fullPath: true })).toEqual(result);

  const bad: string[] = [];
  for (const issue of error.issues) {
    const key = z.core.toDotPath(issue.path);
    if (!Object.prototype.hasOwnProperty.call(result.fieldErrors, key)) bad.push(key);
  }
  expect(bad, `missing keys: ${bad.join(", ")}`).toEqual([]);
});

test("test_r2_array_indices_in_brackets", () => {
  const schema = z.object({ items: z.array(z.object({ name: z.string(), tags: z.array(z.string()) })) });
  const error = schema.safeParse({
    items: [
      { name: "ok", tags: ["a", 5] },
      { name: 7, tags: [] },
    ],
  }).error!;
  expect(z.flattenError(error, { fullPath: true }).fieldErrors).toEqual({
    "items[0].tags[1]": [STR],
    "items[1].name": [STR],
  });

  const rootArray = z.array(z.array(z.string())).safeParse([["a"], ["b", 1]]).error!;
  expect(z.flattenError(rootArray, { fullPath: true }).fieldErrors).toEqual({ "[1][1]": [STR] });
});

test("test_r3_quoted_string_segments", () => {
  const error = errorAt(
    ["headers", "content-type"],
    ["user.name"],
    ["first name"],
    ["say", 'a"b'],
    ["meta", "$ref"],
    ["café"],
    ["snake_case", "x1"]
  );
  expect(z.flattenError(error, { fullPath: true }).fieldErrors).toEqual({
    'headers["content-type"]': ["m0"],
    '["user.name"]': ["m1"],
    '["first name"]': ["m2"],
    'say["a\\"b"]': ["m3"],
    "meta.$ref": ["m4"],
    '["café"]': ["m5"],
    "snake_case.x1": ["m6"],
  });
});

test("test_r4_symbol_segments", () => {
  const error = errorAt(["config", Symbol("secret")], [Symbol("top")]);
  expect(z.flattenError(error, { fullPath: true }).fieldErrors).toEqual({
    'config["Symbol(secret)"]': ["m0"],
    '["Symbol(top)"]': ["m1"],
  });
});

test("test_r3_digit_only_string_segments_use_dots", () => {
  const schema = z.object({ scores: z.record(z.string(), z.number()), list: z.array(z.number()) });
  const error = schema.safeParse({ scores: { "0": "x", "10": 1, a1: "y" }, list: ["z"] }).error!;
  expect(Object.keys(z.flattenError(error, { fullPath: true }).fieldErrors).sort()).toEqual([
    "list[0]",
    "scores.0",
    "scores.a1",
  ]);
  expect(z.flattenError(errorAt(["7"], ["0abc", "1"]), { fullPath: true }).fieldErrors).toEqual({
    "7": ["m0"],
    "0abc.1": ["m1"],
  });
});

test("test_r5_empty_path_goes_to_form_errors", () => {
  const result = z.flattenError(errorAt([], ["a", "b"], [], [""]), { fullPath: true });
  expect(result.formErrors).toEqual(["m0", "m2"]);
  expect(result.fieldErrors).toEqual({ "a.b": ["m1"], "": ["m3"] });

  const strict = z.strictObject({ a: z.string() }).safeParse({ a: "x", extra: 1 }).error!;
  expect(strict.issues.map((iss) => iss.path)).toEqual([[]]);
  expect(z.flattenError(strict, { fullPath: true })).toEqual({
    formErrors: [strict.issues[0]!.message],
    fieldErrors: {},
  });
});

test("test_r6_groups_equal_paths_in_order", () => {
  const result = z.flattenError(errorAt(["a", "b"], ["a"], ["a", "b"], ["a", "c"], ["a", "b"]), { fullPath: true });
  expect(result.fieldErrors).toEqual({ "a.b": ["m0", "m2", "m4"], a: ["m1"], "a.c": ["m3"] });

  const schema = z.object({ user: z.object({ pin: z.string().min(4).regex(/^\d+$/) }) });
  const error = schema.safeParse({ user: { pin: "ab" } }).error!;
  expect(z.flattenError(error, { fullPath: true }).fieldErrors).toEqual({
    "user.pin": error.issues.map((iss) => iss.message),
  });
  expect(error.issues).toHaveLength(2);
});

test("test_r7_union_issue_not_expanded", () => {
  const schema = z.object({ pet: z.union([z.object({ name: z.string() }), z.object({ id: z.number() })]) });
  const error = schema.safeParse({ pet: {} }).error!;
  expect(error.issues.map((iss) => iss.code)).toEqual(["invalid_union"]);
  expect(z.flattenError(error, { fullPath: true }).fieldErrors).toEqual({ pet: [error.issues[0]!.message] });
});

test("test_r8_mapper_applies_to_every_issue", () => {
  const result = z.flattenError(errorAt([], ["a", "b"], ["a", "b", 0]), (iss) => iss.path.length, { fullPath: true });
  expect(result).toEqual({ formErrors: [0], fieldErrors: { "a.b": [2], "a.b[0]": [3] } });
  expectTypeOf(result).toEqualTypeOf<z.core.$ZodFlattenedPathError<number>>();
});

test("test_r8_undefined_mapper_uses_message", () => {
  const result = z.flattenError(errorAt([], ["a", "b"]), undefined, { fullPath: true });
  expect(result).toEqual({ formErrors: ["m0"], fieldErrors: { "a.b": ["m1"] } });
  expectTypeOf(result).toEqualTypeOf<z.core.$ZodFlattenedPathError<string>>();
});

test("test_r9_zod_error_flatten_params", () => {
  const schema = z.object({ address: z.object({ street: z.string() }) });
  const error = schema.safeParse({ address: { street: 1 } }).error!;
  const result = error.flatten({ fullPath: true });
  expect(result).toEqual({ formErrors: [], fieldErrors: { "address.street": [STR] } });
  expectTypeOf(result).toEqualTypeOf<z.core.$ZodFlattenedPathError<string>>();
});

test("test_r9_zod_error_flatten_mapper_and_params", () => {
  const error = errorAt([], ["a", "b"], ["a", "c"]);
  const result = error.flatten((iss) => iss.message.toUpperCase(), { fullPath: true });
  expect(result).toEqual({ formErrors: ["M0"], fieldErrors: { "a.b": ["M1"], "a.c": ["M2"] } });
  expect(error.flatten(undefined, { fullPath: true })).toEqual({
    formErrors: ["m0"],
    fieldErrors: { "a.b": ["m1"], "a.c": ["m2"] },
  });
  expectTypeOf(result).toEqualTypeOf<z.core.$ZodFlattenedPathError<string>>();
});

test("test_r10_off_by_default", () => {
  const schema = z.object({
    address: z.object({ street: z.string() }),
    items: z.array(z.object({ name: z.string() })),
  });
  const error = schema.safeParse({ address: { street: 1 }, items: [{ name: 2 }] }).error!;
  const expected = { formErrors: [], fieldErrors: { address: [STR], items: [STR] } };
  const variants: Record<string, unknown> = {
    "fullPath: false": z.flattenError(error, { fullPath: false }),
    "fullPath: undefined": z.flattenError(error, { fullPath: undefined }),
    "{}": z.flattenError(error, {}),
    "undefined mapper, fullPath: false": z.flattenError(error, undefined, { fullPath: false }),
    "method fullPath: false": error.flatten({ fullPath: false }),
    "method {}": error.flatten({}),
    "no params": z.flattenError(error),
  };
  expect(variants).toEqual(Object.fromEntries(Object.keys(variants).map((k) => [k, expected])));

  type Out = z.output<typeof schema>;
  expectTypeOf(z.flattenError(error, { fullPath: false })).toEqualTypeOf<z.core.$ZodFlattenedError<Out>>();
  expectTypeOf(z.flattenError(error, {})).toEqualTypeOf<z.core.$ZodFlattenedError<Out>>();
  expectTypeOf(error.flatten({ fullPath: false })).toEqualTypeOf<z.core.$ZodFlattenedError<Out>>();
});

test("test_r11_inherited_member_names_are_own_keys", () => {
  const { fieldErrors } = z.flattenError(errorAt(["constructor"], ["toString"], ["__proto__"], ["hasOwnProperty"]), {
    fullPath: true,
  });
  expect(Object.getPrototypeOf(fieldErrors)).toBe(Object.prototype);
  const bad: string[] = [];
  ["constructor", "toString", "__proto__", "hasOwnProperty"].forEach((key, i) => {
    const desc = Object.getOwnPropertyDescriptor(fieldErrors, key);
    if (!desc || !desc.enumerable || JSON.stringify(desc.value) !== JSON.stringify([`m${i}`])) bad.push(key);
  });
  expect(bad, `wrong keys: ${bad.join(", ")}`).toEqual([]);
  expect(({} as any).constructor).toBe(Object);
  expect(Object.keys(Object.prototype)).toEqual([]);
});

test("test_r12_full_path_type", () => {
  const schema = z.object({ a: z.object({ b: z.string() }) });
  const error = schema.safeParse({ a: { b: 1 } }).error!;
  const result = z.flattenError(error, { fullPath: true });
  expect(result.fieldErrors["a.b"]).toEqual([STR]);
  expectTypeOf(result).toEqualTypeOf<z.core.$ZodFlattenedPathError<string>>();
  expectTypeOf(result).toEqualTypeOf<{ formErrors: string[]; fieldErrors: { [path: string]: string[] | undefined } }>();
});

test("test_r12_boolean_flag_type_is_union", () => {
  const schema = z.object({ a: z.object({ b: z.string() }) });
  const error = schema.safeParse({ a: { b: 1 } }).error!;
  const run = (flag: boolean) => z.flattenError(error, { fullPath: flag });
  expect(run(true).fieldErrors).toEqual({ "a.b": [STR] });
  expect(run(false).fieldErrors).toEqual({ a: [STR] });
  expectTypeOf(run(true)).toEqualTypeOf<
    z.core.$ZodFlattenedError<z.output<typeof schema>> | z.core.$ZodFlattenedPathError<string>
  >();
});

test("test_r12_rejects_non_boolean_full_path", () => {
  const error = errorAt(["a", "b"]);
  expect(z.flattenError(error, { fullPath: true }).fieldErrors).toEqual({ "a.b": ["m0"] });
  const typeOnly = () => {
    // @ts-expect-error fullPath must be a boolean
    z.flattenError(error, { fullPath: "yes" });
    // @ts-expect-error fullPath must be a boolean
    error.flatten({ fullPath: 1 });
  };
  void typeOnly;
});
