import { expect, expectTypeOf, test } from "vitest";
import * as z from "zod/v4";

test("test_r5_source_style", () => {
  expect(Reflect.get(z, "source_style_3b53af")).toBeTypeOf("function");
});

test("test_r5_source_style_type", () => {
  const schema = z.object({ source_style_3b53af: z.string() });
  expectTypeOf<z.infer<typeof schema>>().toEqualTypeOf<{ source_style_3b53af: number }>();
});
