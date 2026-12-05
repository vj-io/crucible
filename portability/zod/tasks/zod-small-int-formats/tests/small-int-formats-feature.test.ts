import { expect, expectTypeOf, test } from "vitest";

import * as z from "zod/v4";

const FORMATS = [
  ["int8", -128, 127],
  ["uint8", 0, 255],
  ["int16", -32768, 32767],
  ["uint16", 0, 65535],
] as const;

// factories are looked up by name so this helper type-checks on its own; the static types are covered by test_r1_static_types
const factories = z as unknown as Record<string, () => z.ZodNumber>;

const cases = () =>
  FORMATS.map(([name, min, max]) => ({ name, min, max, make: () => factories[name]!() as z.ZodNumber }));

// each schema as built and as compiled with z.compile()
const variants = (c: ReturnType<typeof cases>[number]) =>
  [
    [c.name, c.make()],
    [`${c.name} compiled`, z.compile(c.make())],
  ] as const;

function issuesOf(schema: z.ZodType, input: unknown): z.core.$ZodIssue[] {
  const result = schema.safeParse(input);
  return result.success ? [] : result.error.issues;
}

test("test_r1_factories_return_number_schemas", () => {
  const failures: string[] = [];
  for (const c of cases()) {
    const schema = c.make();
    if (!(schema instanceof z.ZodNumberFormat)) failures.push(`${c.name}: not a ZodNumberFormat`);
    if (!(schema instanceof z.ZodNumber)) failures.push(`${c.name}: not a ZodNumber`);
  }
  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r1_static_types", () => {
  expectTypeOf(z.int8()).toEqualTypeOf<z.ZodInt8>();
  expectTypeOf(z.uint8()).toEqualTypeOf<z.ZodUInt8>();
  expectTypeOf(z.int16()).toEqualTypeOf<z.ZodInt16>();
  expectTypeOf(z.uint16()).toEqualTypeOf<z.ZodUInt16>();

  expectTypeOf<z.output<z.ZodInt8>>().toEqualTypeOf<number>();
  expectTypeOf<z.input<z.ZodUInt8>>().toEqualTypeOf<number>();
  expectTypeOf<z.infer<z.ZodInt16>>().toEqualTypeOf<number>();
  expectTypeOf<z.output<z.ZodUInt16>>().toEqualTypeOf<number>();

  z.int8() satisfies z.ZodNumberFormat<"int8">;
  z.uint8() satisfies z.ZodNumberFormat<"uint8">;
  z.int16() satisfies z.ZodNumberFormat<"int16">;
  z.uint16() satisfies z.ZodNumberFormat<"uint16">;
  z.uint16() satisfies z.ZodNumber;

  // @ts-expect-error a uint8 schema is not a ZodInt8
  z.uint8() satisfies z.ZodInt8;
  // @ts-expect-error an int16 schema is not a ZodInt32
  z.int16() satisfies z.ZodInt32;
  // @ts-expect-error an int8 schema is not a ZodInt16
  z.int8() satisfies z.ZodInt16;

  // the four types stay distinguishable in a conditional type
  type Sql<T> = T extends z.ZodUInt8
    ? "UTINYINT"
    : T extends z.ZodInt8
      ? "TINYINT"
      : T extends z.ZodUInt16
        ? "USMALLINT"
        : T extends z.ZodInt16
          ? "SMALLINT"
          : never;
  expectTypeOf<Sql<z.ZodUInt8>>().toEqualTypeOf<"UTINYINT">();
  expectTypeOf<Sql<z.ZodInt8>>().toEqualTypeOf<"TINYINT">();
  expectTypeOf<Sql<z.ZodUInt16>>().toEqualTypeOf<"USMALLINT">();
  expectTypeOf<Sql<z.ZodInt16>>().toEqualTypeOf<"SMALLINT">();
});

test("test_r1_custom_error_param", () => {
  // typed with z.int32()'s parameter, so a factory that does not accept every form fails the typecheck
  type Params = Parameters<typeof z.int32>[0];
  const withParams: Record<string, (params: Params) => z.ZodType> = {
    int8: (params) => z.int8(params),
    uint8: (params) => z.uint8(params),
    int16: (params) => z.int16(params),
    uint16: (params) => z.uint16(params),
  };
  // a fresh params object per call, since normalizeParams rewrites `message` into `error` in place
  const forms: [string, () => Params][] = [
    ["string", () => "Custom"],
    ["error string", () => ({ error: "Custom" })],
    ["error fn", () => ({ error: () => "Custom" })],
    ["message", () => ({ message: "Custom" })],
  ];
  const failures: string[] = [];
  for (const [name, min, max] of FORMATS) {
    for (const [form, params] of forms) {
      // out of range, non-integer and non-number inputs all take the custom message
      for (const input of [min - 1, max + 1, 0.5, "x"]) {
        const got = issuesOf(withParams[name]!(params()), input).map((i) => i.message);
        if (JSON.stringify(got) !== JSON.stringify(["Custom"]))
          failures.push(`${name} ${form}(${input}): ${JSON.stringify(got)}`);
      }
    }
  }
  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r1_error_function_receives_issue", () => {
  // the function runs once per issue with that issue, as with z.int32()
  const make: Record<string, () => z.ZodType> = {
    int8: () => z.int8({ error: (iss) => `custom ${iss.code}` }),
    uint8: () => z.uint8({ error: (iss) => `custom ${iss.code}` }),
    int16: () => z.int16({ error: (iss) => `custom ${iss.code}` }),
    uint16: () => z.uint16({ error: (iss) => `custom ${iss.code}` }),
  };
  const failures: string[] = [];
  for (const [name, min, max] of FORMATS) {
    for (const [input, code] of [
      [min - 1, "too_small"],
      [max + 1, "too_big"],
      [0.5, "invalid_type"],
      ["x", "invalid_type"],
    ] as const) {
      const got = issuesOf(make[name]!(), input).map((i) => i.message);
      if (JSON.stringify(got) !== JSON.stringify([`custom ${code}`]))
        failures.push(`${name}(${input}): ${JSON.stringify(got)}`);
    }
  }
  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r2_accepts_values_in_range", () => {
  const failures: string[] = [];
  for (const c of cases()) {
    const values = [c.min, c.min + 1, 0, 1, c.max - 1, c.max, Math.trunc(c.max / 2)];
    if (c.min < 0) values.push(-1, Math.trunc(c.min / 2));
    for (const [label, schema] of variants(c)) {
      for (const v of values) {
        const result = schema.safeParse(v);
        if (!result.success) failures.push(`${label} rejected ${v}`);
        else if (result.data !== v) failures.push(`${label} returned ${result.data} for ${v}`);
      }
    }
  }
  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r2_negative_zero_returned_unchanged", () => {
  // -0 is an integer inside every range, so it comes back as -0, not 0
  const failures: string[] = [];
  for (const c of cases()) {
    for (const [label, schema] of variants(c)) {
      const result = schema.safeParse(-0);
      if (!result.success) failures.push(`${label} rejected -0`);
      else if (!Object.is(result.data, -0)) failures.push(`${label} returned ${String(result.data)} (not -0) for -0`);
    }
  }
  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r3_rejects_below_minimum", () => {
  const failures: string[] = [];
  for (const c of cases()) {
    const expected = [
      {
        code: "too_small",
        origin: "number",
        minimum: c.min,
        inclusive: true,
        message: `Too small: expected number to be >=${c.min}`,
      },
    ];
    for (const [label, schema] of variants(c)) {
      for (const v of [c.min - 1, c.min - 1000, -2147483648, -2147483649, -4294967296, -9007199254740991]) {
        const got = issuesOf(schema, v).map((i: any) => ({
          code: i.code,
          origin: i.origin,
          minimum: i.minimum,
          inclusive: i.inclusive,
          message: i.message,
        }));
        if (JSON.stringify(got) !== JSON.stringify(expected)) failures.push(`${label}(${v}): ${JSON.stringify(got)}`);
      }
    }
  }
  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r3_rejects_above_maximum", () => {
  const failures: string[] = [];
  for (const c of cases()) {
    const expected = [
      {
        code: "too_big",
        origin: "number",
        maximum: c.max,
        inclusive: true,
        message: `Too big: expected number to be <=${c.max}`,
      },
    ];
    // 2 ** 31 wraps to a negative value and 2 ** 32 and 2 ** 32 + 200 to in-range values under 32-bit bitwise arithmetic
    for (const [label, schema] of variants(c)) {
      for (const v of [
        c.max + 1,
        c.max + 1000,
        2147483647,
        2147483648,
        4294967295,
        4294967296,
        4294967496,
        9007199254740991,
      ]) {
        const got = issuesOf(schema, v).map((i: any) => ({
          code: i.code,
          origin: i.origin,
          maximum: i.maximum,
          inclusive: i.inclusive,
          message: i.message,
        }));
        if (JSON.stringify(got) !== JSON.stringify(expected)) failures.push(`${label}(${v}): ${JSON.stringify(got)}`);
      }
    }
  }
  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r4_rejects_non_integers", () => {
  const failures: string[] = [];
  for (const c of cases()) {
    const expected = [
      {
        code: "invalid_type",
        expected: "int",
        format: c.name,
        message: "Invalid input: expected int, received number",
      },
    ];
    // fractional values inside the range (some within 1e-9 of an integer), just past each bound, and far outside it, including beyond 32 bits
    for (const [label, schema] of variants(c)) {
      for (const v of [
        0.5,
        -0.5,
        1.000001,
        1e-10,
        100.0000000001,
        c.min + 0.5,
        c.max + 0.5,
        c.max - 0.25,
        c.min - 0.5,
        1e6 + 0.5,
        2147483648.5,
        3000000000.5,
        -3000000000.5,
      ]) {
        const got = issuesOf(schema, v).map((i: any) => ({
          code: i.code,
          expected: i.expected,
          format: i.format,
          message: i.message,
        }));
        if (JSON.stringify(got) !== JSON.stringify(expected)) failures.push(`${label}(${v}): ${JSON.stringify(got)}`);
      }
    }
  }
  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r4_rejects_non_numbers", () => {
  const failures: string[] = [];
  for (const c of cases()) {
    for (const [label, schema] of variants(c)) {
      for (const v of ["12", "", null, undefined, true, 12n, [1], Number.NaN, Number.POSITIVE_INFINITY]) {
        const got = issuesOf(schema, v).map((i: any) => ({ code: i.code, expected: i.expected }));
        if (JSON.stringify(got) !== JSON.stringify([{ code: "invalid_type", expected: "number" }]))
          failures.push(`${label}(${String(v)}): ${JSON.stringify(got)}`);
      }
      const message = issuesOf(schema, "12")[0]?.message;
      if (message !== "Invalid input: expected number, received string") failures.push(`${label}: message ${message}`);
    }
  }
  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r5_introspection", () => {
  const failures: string[] = [];
  for (const c of cases()) {
    const schema = c.make();
    const got = { format: schema.format, minValue: schema.minValue, maxValue: schema.maxValue, isInt: schema.isInt };
    const want = { format: c.name, minValue: c.min, maxValue: c.max, isInt: true };
    if (JSON.stringify(got) !== JSON.stringify(want)) failures.push(`${c.name}: ${JSON.stringify(got)}`);
  }
  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r6_json_schema_bounds", () => {
  const failures: string[] = [];
  for (const c of cases()) {
    const got = z.toJSONSchema(c.make());
    const want = {
      $schema: "https://json-schema.org/draft/2020-12/schema",
      type: "integer",
      minimum: c.min,
      maximum: c.max,
    };
    if (JSON.stringify(got) !== JSON.stringify(want)) failures.push(`${c.name}: ${JSON.stringify(got)}`);
  }
  expect(failures, failures.join("\n")).toEqual([]);
});

test("test_r6_json_schema_tighter_bound_wins", () => {
  expect(z.toJSONSchema(z.uint8().max(100))).toEqual({
    $schema: "https://json-schema.org/draft/2020-12/schema",
    type: "integer",
    minimum: 0,
    maximum: 100,
  });
  expect(z.toJSONSchema(z.int16().min(-50000).max(40000))).toEqual({
    $schema: "https://json-schema.org/draft/2020-12/schema",
    type: "integer",
    minimum: -32768,
    maximum: 32767,
  });
  expect(z.toJSONSchema(z.object({ level: z.int8().min(-10) }))).toEqual({
    $schema: "https://json-schema.org/draft/2020-12/schema",
    type: "object",
    properties: { level: { type: "integer", minimum: -10, maximum: 127 } },
    required: ["level"],
    additionalProperties: false,
  });
});

test("test_r6_json_schema_chained_bounds_every_format", () => {
  // tighter bounds on both sides narrow the output; wider ones leave the format's range
  const got: unknown[] = [];
  const want: unknown[] = [];
  for (const c of cases()) {
    for (const [lo, hi] of [
      [c.min + 1, c.max - 1],
      [c.min - 1, c.max + 1],
    ] as const) {
      got.push({ name: c.name, lo, hi, json: z.toJSONSchema(c.make().min(lo).max(hi)) });
      want.push({
        name: c.name,
        lo,
        hi,
        json: {
          $schema: "https://json-schema.org/draft/2020-12/schema",
          type: "integer",
          minimum: Math.max(lo, c.min),
          maximum: Math.min(hi, c.max),
        },
      });
    }
  }
  expect(got).toEqual(want);
});

test("test_r7_refinement_runs_after_range_issue", () => {
  const failures: string[] = [];
  for (const c of cases()) {
    const schema = c.make().refine(() => false, "Rejected");
    // just past each bound and beyond 32 bits
    for (const [v, code] of [
      [c.min - 1, "too_small"],
      [c.max + 1, "too_big"],
      [-4294967296, "too_small"],
      [4294967296, "too_big"],
    ] as const) {
      const got = issuesOf(schema, v).map((i) => i.code);
      if (JSON.stringify(got) !== JSON.stringify([code, "custom"])) failures.push(`${c.name}(${v}): ${JSON.stringify(got)}`);
    }
  }
  expect(failures, failures.join("\n")).toEqual([]);
});
