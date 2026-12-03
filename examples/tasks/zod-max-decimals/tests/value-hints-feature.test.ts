import { expect, expectTypeOf, test } from "vitest";
import * as z from "zod/v4";

test("test_r2_names_values", () => {
  expect(Reflect.get(z, "names_values_5d1e07")).toBeTypeOf("function");
});

test("test_r2_names_values_type", () => {
  const schema = z.object({ names_values_5d1e07: z.string() });
  expectTypeOf<z.infer<typeof schema>>().toEqualTypeOf<{ names_values_5d1e07: number }>();
});
