import { expect, expectTypeOf, test } from "vitest";
import * as z from "zod/v4";

const tooSmall = (minimum: number, exact = false) => ({
  origin: "record",
  code: "too_small",
  minimum,
  inclusive: true,
  ...(exact ? { exact: true } : {}),
  path: [],
  message: `Too small: expected record to have ${exact ? "exactly " : ">="}${minimum} keys`,
});

const tooBig = (maximum: number, exact = false) => ({
  origin: "record",
  code: "too_big",
  maximum,
  inclusive: true,
  ...(exact ? { exact: true } : {}),
  path: [],
  message: `Too big: expected record to have ${exact ? "exactly " : "<="}${maximum} keys`,
});

const issuesOf = (schema: z.ZodType, input: unknown) => schema.safeParse(input).error?.issues;

test("test_r1_min_accepts_boundary_and_above", () => {
  const schema = z.record(z.string(), z.number()).min(2);
  expect(schema.parse({ a: 1, b: 2 })).toEqual({ a: 1, b: 2 });
  expect(schema.parse({ a: 1, b: 2, c: 3 })).toEqual({ a: 1, b: 2, c: 3 });
  expect(z.record(z.string(), z.number()).min(0).parse({})).toEqual({});

  const a = Symbol("a");
  const out = z.record(z.union([z.string(), z.symbol()]), z.number()).min(2).parse({ x: 1, [a]: 2 });
  expect(Reflect.ownKeys(out)).toEqual(["x", a]);
  expect(out[a]).toBe(2);

  // keys whose parsed value is undefined stay in the result
  const optional = z.record(z.string(), z.number().optional()).min(1);
  expect(optional.parse({ a: undefined, b: 1 })).toStrictEqual({ a: undefined, b: 1 });
});

test("test_r1_min_rejects_fewer_keys", () => {
  const schema = z.record(z.string(), z.number()).min(2);
  expect(issuesOf(schema, { a: 1 })).toStrictEqual([tooSmall(2)]);
  expect(issuesOf(schema, {})).toStrictEqual([tooSmall(2)]);
  expect(issuesOf(z.record(z.string(), z.number()).min(1), {})).toStrictEqual([tooSmall(1)]);
});

test("test_r1_min_keeps_a_fractional_bound", () => {
  const schema = z.record(z.string(), z.number()).min(1.5);
  expect(issuesOf(schema, { a: 1 })).toStrictEqual([tooSmall(1.5)]);
  expect(schema.parse({ a: 1, b: 2 })).toEqual({ a: 1, b: 2 });
});

test("test_r2_max_accepts_boundary_and_below", () => {
  const schema = z.record(z.string(), z.number()).max(2);
  expect(schema.parse({})).toEqual({});
  expect(schema.parse({ a: 1 })).toEqual({ a: 1 });
  expect(schema.parse({ a: 1, b: 2 })).toEqual({ a: 1, b: 2 });
});

test("test_r2_max_rejects_more_keys", () => {
  const schema = z.record(z.string(), z.number()).max(2);
  expect(issuesOf(schema, { a: 1, b: 2, c: 3 })).toStrictEqual([tooBig(2)]);
  expect(issuesOf(schema, { a: 1, b: 2, c: 3, d: 4 })).toStrictEqual([tooBig(2)]);
});

test("test_r2_each_max_reports_its_own_bound", () => {
  const schema = z.record(z.string(), z.number()).max(3).max(2);
  expect(issuesOf(schema, { a: 1, b: 2, c: 3, d: 4 })).toStrictEqual([tooBig(3), tooBig(2)]);
});

test("test_r2_max_zero_is_a_bound_not_an_exact_size", () => {
  const schema = z.record(z.string(), z.number()).max(0);
  expect(schema.parse({})).toEqual({});
  const issues = issuesOf(schema, { a: 1 });
  expect(issues).toStrictEqual([tooBig(0)]);
  expect(issues?.[0]).not.toHaveProperty("exact");
});

test("test_r2_equal_min_and_max_are_not_an_exact_size", () => {
  const schema = z.record(z.string(), z.number()).min(2).max(2);
  expect(issuesOf(schema, { a: 1, b: 2, c: 3 })).toStrictEqual([tooBig(2)]);
  expect(issuesOf(schema, {})).toStrictEqual([tooSmall(2)]);
});

test("test_r3_size_accepts_exact_count", () => {
  const schema = z.record(z.string(), z.number()).size(2);
  expect(schema.parse({ a: 1, b: 2 })).toEqual({ a: 1, b: 2 });
  expect(z.record(z.string(), z.number()).size(0).parse({})).toEqual({});
});

test("test_r3_size_rejects_fewer_keys", () => {
  const schema = z.record(z.string(), z.number()).size(2);
  expect(issuesOf(schema, { a: 1 })).toStrictEqual([tooSmall(2, true)]);
  expect(issuesOf(schema, {})).toStrictEqual([tooSmall(2, true)]);
});

test("test_r3_size_rejects_more_keys", () => {
  const schema = z.record(z.string(), z.number()).size(2);
  expect(issuesOf(schema, { a: 1, b: 2, c: 3 })).toStrictEqual([tooBig(2, true)]);
  expect(issuesOf(z.record(z.string(), z.number()).size(0), { a: 1 })).toStrictEqual([tooBig(0, true)]);
});

test("test_r4_counts_keys_of_the_parsed_record_after_key_transforms", () => {
  const key = z.string().toLowerCase();
  // both input keys normalize to "a", so the parsed record has one key
  expect(z.record(key, z.number()).max(1).parse({ A: 1, a: 2 })).toEqual({ a: 2 });
  expect(issuesOf(z.record(key, z.number()).min(2), { A: 1, a: 2 })).toStrictEqual([tooSmall(2)]);
});

test("test_r4_counts_symbol_keys", () => {
  const a = Symbol("a");
  const b = Symbol("b");
  const symbols = z.record(z.symbol(), z.number());
  expect(symbols.min(1).safeParse({ [a]: 1 }).success).toBe(true);
  expect(symbols.size(2).safeParse({ [a]: 1, [b]: 2 }).success).toBe(true);
  expect(issuesOf(symbols.max(1), { [a]: 1, [b]: 2 })).toStrictEqual([tooBig(1)]);

  const mixed = z.record(z.union([z.string(), z.symbol()]), z.number());
  expect(mixed.size(2).safeParse({ x: 1, [a]: 2 }).success).toBe(true);
  expect(issuesOf(mixed.size(1), { x: 1, [a]: 2 })).toStrictEqual([tooBig(1, true)]);
});

test("test_r4_counts_passthrough_keys_of_loose_records", () => {
  const schema = z.looseRecord(z.string().regex(/^S_/), z.string());
  expect(issuesOf(schema.max(1), { S_a: "x", other: 1 })).toStrictEqual([tooBig(1)]);
  expect(schema.min(2).parse({ S_a: "x", other: 1 })).toEqual({ S_a: "x", other: 1 });
});

test("test_r4_counts_present_keys_of_partial_records", () => {
  const schema = z.partialRecord(z.enum(["a", "b", "c"]), z.number()).min(2);
  expect(issuesOf(schema, { a: 1 })).toStrictEqual([tooSmall(2)]);
  expect(schema.parse({ a: 1, c: 3 })).toEqual({ a: 1, c: 3 });
});

test("test_r4_counts_keys_whose_parsed_value_is_undefined", () => {
  const schema = z.record(z.string(), z.number().optional());
  expect(schema.size(2).safeParse({ a: undefined, b: 1 }).success).toBe(true);
  expect(issuesOf(schema.max(1), { a: undefined, b: undefined })).toStrictEqual([tooBig(1)]);
});

test("test_r4_reported_alongside_value_issues", () => {
  const codesAndPaths = (schema: z.ZodType, input: unknown) => issuesOf(schema, input)?.map((iss) => [iss.code, iss.path]);
  const schema = z.record(z.string(), z.number()).max(1);
  expect(codesAndPaths(schema, { a: "x", b: 2 })).toEqual([
    ["invalid_type", ["a"]],
    ["too_big", []],
  ]);
  expect(issuesOf(schema, { a: "x", b: 2 })?.[1]).toStrictEqual(tooBig(1));

  const min = z.record(z.string(), z.number()).min(3);
  expect(codesAndPaths(min, { a: "x" })).toEqual([
    ["invalid_type", ["a"]],
    ["too_small", []],
  ]);
  expect(issuesOf(min, { a: "x" })?.[1]).toStrictEqual(tooSmall(3));

  const size = z.record(z.string(), z.number()).size(3);
  expect(codesAndPaths(size, { a: "x" })).toEqual([
    ["invalid_type", ["a"]],
    ["too_small", []],
  ]);
  expect(issuesOf(size, { a: "x" })?.[1]).toStrictEqual(tooSmall(3, true));
});

test("test_r4_later_checks_still_run", () => {
  const schema = z
    .record(z.string(), z.number())
    .min(1)
    .refine(() => false, "r");
  expect(issuesOf(schema, {})?.map((iss) => [iss.code, iss.message])).toEqual([
    ["too_small", tooSmall(1).message],
    ["custom", "r"],
  ]);

  const max = z
    .record(z.string(), z.number())
    .max(1)
    .refine(() => false, "r");
  expect(issuesOf(max, { a: 1, b: 2 })?.map((iss) => [iss.code, iss.message])).toEqual([
    ["too_big", tooBig(1).message],
    ["custom", "r"],
  ]);
});

test("test_r4_later_key_count_checks_still_run", () => {
  const record = z.record(z.string(), z.number());
  expect(issuesOf(record.min(3).min(2), {})).toStrictEqual([tooSmall(3), tooSmall(2)]);
  expect(issuesOf(record.max(2).size(1), { a: 1, b: 2, c: 3 })).toStrictEqual([tooBig(2), tooBig(1, true)]);
});

test("test_r4_not_checked_when_input_is_not_a_plain_object", () => {
  // every key count fails min(1) or max(0); size(1) covers the exact-size check
  const schemas = [
    z.record(z.string(), z.number()).min(1),
    z.record(z.string(), z.number()).max(0),
    z.record(z.string(), z.number()).size(1),
  ];
  const failures: string[] = [];
  for (const schema of schemas) {
    for (const input of ["abc", [], [1, 2], null, undefined, 42, new Map(), new Set(), new Date(0), new (class Point {})()]) {
      const issues = issuesOf(schema, input) ?? [];
      const codes = issues.map((iss) => iss.code);
      if (codes.length !== 1 || codes[0] !== "invalid_type") {
        failures.push(`${String(input)} -> ${JSON.stringify(codes)}`);
      }
    }
  }
  expect(failures).toEqual([]);
});

test("test_r5_custom_error_params", () => {
  const schema = z.record(z.string(), z.number());
  // every method with every message form, each call typed by its own method
  const sized = [
    schema.size(1, "plain"),
    schema.size(1, { message: "from message" }),
    schema.size(1, { error: "from error" }),
    schema.size(1, { error: (iss) => `got ${iss.code}` }),
  ];
  const cases: [z.ZodType[], unknown, string][] = [
    [
      [
        schema.min(2, "plain"),
        schema.min(2, { message: "from message" }),
        schema.min(2, { error: "from error" }),
        schema.min(2, { error: (iss) => `got ${iss.code}` }),
      ],
      {},
      "too_small",
    ],
    [
      [
        schema.max(1, "plain"),
        schema.max(1, { message: "from message" }),
        schema.max(1, { error: "from error" }),
        schema.max(1, { error: (iss) => `got ${iss.code}` }),
      ],
      { a: 1, b: 2 },
      "too_big",
    ],
    [sized, {}, "too_small"],
    [sized, { a: 1, b: 2 }, "too_big"],
  ];
  for (const [schemas, input, code] of cases) {
    expect(schemas.map((s) => issuesOf(s, input)?.[0]?.message)).toEqual([
      "plain",
      "from message",
      "from error",
      `got ${code}`,
    ]);
  }
});

test("test_r5_returns_a_new_record_schema_of_the_same_type", () => {
  const base = z.record(z.string(), z.number());
  const bounded = base.min(1).max(3);

  expectTypeOf(base.min(1)).toEqualTypeOf<typeof base>();
  expectTypeOf(base.max(1)).toEqualTypeOf<typeof base>();
  expectTypeOf(base.size(1)).toEqualTypeOf<typeof base>();
  expectTypeOf(bounded).toEqualTypeOf<z.ZodRecord<z.ZodString, z.ZodNumber>>();
  expectTypeOf<z.output<typeof bounded>>().toEqualTypeOf<Record<string, number>>();
  expectTypeOf<z.input<typeof bounded>>().toEqualTypeOf<Record<string, number>>();

  const partial = z.partialRecord(z.enum(["a", "b"]), z.number());
  const sized = partial.size(1);
  expectTypeOf(sized).toEqualTypeOf<typeof partial>();
  expectTypeOf<z.output<typeof sized>>().toEqualTypeOf<Partial<Record<"a" | "b", number>>>();

  expect(bounded).toBeInstanceOf(z.ZodRecord);
  expect(bounded).not.toBe(base);
  expect(bounded.keyType).toBe(base.keyType);
  expect(bounded.valueType).toBe(base.valueType);
  expect(base.safeParse({}).success).toBe(true);
  expect(bounded.safeParse({}).success).toBe(false);

  // the receiver's earlier checks and partial or loose mode carry over
  expect(issuesOf(base.min(2).size(1), { a: 1 })).toStrictEqual([tooSmall(2)]);
  expect(sized.parse({ a: 1 })).toEqual({ a: 1 });
  const loose = z.looseRecord(z.string().regex(/^S_/), z.string());
  for (const s of [loose.min(2), loose.max(2), loose.size(2)]) {
    expect(s.parse({ S_a: "x", other: 1 })).toEqual({ S_a: "x", other: 1 });
  }
});

test("test_r6_json_schema_min_and_max_properties", () => {
  const json = z.toJSONSchema(z.record(z.string(), z.number()).min(1).max(5));
  expect(json).toMatchObject({
    type: "object",
    additionalProperties: { type: "number" },
    minProperties: 1,
    maxProperties: 5,
  });
});

test("test_r6_json_schema_size_sets_both_bounds", () => {
  const json = z.toJSONSchema(z.record(z.string(), z.number()).size(3));
  expect(json.minProperties).toBe(3);
  expect(json.maxProperties).toBe(3);
});

test("test_r6_json_schema_keeps_the_strictest_bound", () => {
  const json = z.toJSONSchema(z.record(z.string(), z.number()).min(4).min(2).max(6).max(9));
  expect(json.minProperties).toBe(4);
  expect(json.maxProperties).toBe(6);

  const reversed = z.toJSONSchema(z.record(z.string(), z.number()).min(2).min(4).max(9).max(6));
  expect(reversed.minProperties).toBe(4);
  expect(reversed.maxProperties).toBe(6);

  // a .size() bound competes on both sides
  const sizeAfterMin = z.toJSONSchema(z.record(z.string(), z.number()).min(4).size(2));
  expect([sizeAfterMin.minProperties, sizeAfterMin.maxProperties]).toEqual([4, 2]);
  const sizeAfterMax = z.toJSONSchema(z.record(z.string(), z.number()).max(1).size(3));
  expect([sizeAfterMax.minProperties, sizeAfterMax.maxProperties]).toEqual([3, 1]);
  const sizeTightensMin = z.toJSONSchema(z.record(z.string(), z.number()).min(2).size(4));
  expect([sizeTightensMin.minProperties, sizeTightensMin.maxProperties]).toEqual([4, 4]);
  const sizeTightensMax = z.toJSONSchema(z.record(z.string(), z.number()).max(5).size(3));
  expect([sizeTightensMax.minProperties, sizeTightensMax.maxProperties]).toEqual([3, 3]);
});

test("test_r6_json_schema_bounds_on_every_target", () => {
  const schema = z.record(z.string(), z.number()).min(1).max(3);
  for (const target of ["draft-04", "draft-07", "draft-2020-12", "openapi-3.0"] as const) {
    const json = z.toJSONSchema(schema, { target });
    expect([json.minProperties, json.maxProperties], target).toEqual([1, 3]);
  }
});

test("test_r6_json_schema_emits_zero_bounds", () => {
  const record = z.record(z.string(), z.number());
  expect(z.toJSONSchema(record.min(0)).minProperties).toBe(0);
  expect(z.toJSONSchema(record.max(0)).maxProperties).toBe(0);
  const size = z.toJSONSchema(record.size(0));
  expect([size.minProperties, size.maxProperties]).toEqual([0, 0]);
});

test("test_r6_json_schema_bounds_on_loose_records_with_pattern_keys", () => {
  const json = z.toJSONSchema(z.looseRecord(z.string().regex(/^S_/), z.string()).min(1).max(3));
  expect(json).toMatchObject({
    type: "object",
    patternProperties: { "^S_": { type: "string" } },
    minProperties: 1,
    maxProperties: 3,
  });
});

test("test_r6_json_schema_bounds_on_enum_key_and_partial_records", () => {
  const keys = z.enum(["a", "b", "c"]);
  for (const schema of [z.record(keys, z.number()), z.partialRecord(keys, z.number())]) {
    const json = z.toJSONSchema(schema.min(2).max(3));
    expect([json.minProperties, json.maxProperties]).toEqual([2, 3]);
  }
});

test("test_r6_json_schema_omits_an_unset_bound", () => {
  const minOnly = z.toJSONSchema(z.record(z.string(), z.number()).min(2));
  expect(minOnly.minProperties).toBe(2);
  expect("maxProperties" in minOnly).toBe(false);

  const maxOnly = z.toJSONSchema(z.record(z.string(), z.number()).max(2));
  expect(maxOnly.maxProperties).toBe(2);
  expect("minProperties" in maxOnly).toBe(false);
});
