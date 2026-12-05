import { expect, expectTypeOf, test } from "vitest";
import * as z from "zod/v4";

test("test_r5_count_style", () => {
  expect(Reflect.get(z, "count_style_8ed716")).toBeTypeOf("function");
});

test("test_r5_count_style_type", () => {
  const schema = z.object({ count_style_8ed716: z.string() });
  expectTypeOf<z.infer<typeof schema>>().toEqualTypeOf<{ count_style_8ed716: number }>();
});
