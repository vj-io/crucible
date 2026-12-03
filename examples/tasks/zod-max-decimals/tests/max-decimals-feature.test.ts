import { expect, expectTypeOf, test } from "vitest";
import * as z from "zod/v4";

test("test_r1_returns_a_chainable_number_schema", () => {
  const schema = z.number().maxDecimals(2);
  expectTypeOf(schema).toEqualTypeOf<z.ZodNumber>();
  expectTypeOf(z.number().maxDecimals(1, "msg").maxDecimals(0, { message: "m" })).toEqualTypeOf<z.ZodNumber>();
  expect(schema).toBeInstanceOf(z.ZodNumber);
  expect(schema.min(0).parse(1.5)).toBe(1.5);
});

test("test_r2_accepts_at_most_max_decimal_places", () => {
  const two = z.number().maxDecimals(2);
  const wrong: number[] = [];
  for (const v of [0, 7, -3, 1.2, 1.25, -1.25, 100.01, 0.1]) {
    if (!two.safeParse(v).success) wrong.push(v);
  }
  for (const v of [1.255, 0.001, -1.125, 3.14159]) {
    if (two.safeParse(v).success) wrong.push(v);
  }
  expect(wrong).toEqual([]);
});

test("test_r2_zero_accepts_integers_only", () => {
  const zero = z.number().maxDecimals(0);
  expect([5, -5, 0, 1e21].map((v) => zero.safeParse(v).success)).toEqual([true, true, true, true]);
  expect([0.5, -0.1].map((v) => zero.safeParse(v).success)).toEqual([false, false]);
});

test("test_r3_counts_exponent_forms", () => {
  const cases: [number, number, boolean][] = [
    [1e-7, 6, false],
    [1e-7, 7, true],
    [1.5e-3, 3, false],
    [1.5e-3, 4, true],
    [2.5e-10, 10, false],
    [2.5e-10, 11, true],
    [1.25e21, 0, true],
  ];
  const wrong = cases.filter(([v, max, ok]) => z.number().maxDecimals(max).safeParse(v).success !== ok);
  expect(wrong).toEqual([]);
});

test("test_r4_default_issue", () => {
  const result = z.object({ price: z.number().maxDecimals(2) }).safeParse({ price: 1.999 });
  expect(result.success).toBe(false);
  expect(result.error?.issues).toEqual([
    expect.objectContaining({ code: "custom", path: ["price"], message: "Expected at most 2 decimal places" }),
  ]);
});

test("test_r4_custom_message", () => {
  expect(z.number().maxDecimals(1, "too precise").safeParse(0.25).error?.issues[0]?.message).toBe("too precise");
  expect(z.number().maxDecimals(1, { message: "nope" }).safeParse(0.25).error?.issues[0]?.message).toBe("nope");
  expect(z.number().maxDecimals(3, {}).safeParse(0.0001).error?.issues[0]?.message).toBe(
    "Expected at most 3 decimal places"
  );
});

test("test_r4_other_checks_still_apply", () => {
  const result = z.number().maxDecimals(1).safeParse("1.5");
  expect(result.success).toBe(false);
  expect(result.error?.issues[0]?.code).toBe("invalid_type");
});

test("test_r5_rejects_an_invalid_max", () => {
  const wrong: number[] = [];
  for (const bad of [-1, 1.5, Number.NaN, Number.POSITIVE_INFINITY]) {
    let error: unknown;
    try {
      z.number().maxDecimals(bad);
    } catch (e) {
      error = e;
    }
    if (!(error instanceof RangeError) || !String((error as Error).message).includes(String(bad))) wrong.push(bad);
  }
  expect(wrong).toEqual([]);
});
