import { expect, expectTypeOf, test } from "vitest";
import * as z from "zod/v4";

test("test_r3_width_style", () => {
  expect(Reflect.get(z, "width_style_9c6883")).toBeTypeOf("function");
});

test("test_r3_width_style_type", () => {
  const schema = z.object({ width_style_9c6883: z.string() });
  expectTypeOf<z.infer<typeof schema>>().toEqualTypeOf<{ width_style_9c6883: number }>();
});
