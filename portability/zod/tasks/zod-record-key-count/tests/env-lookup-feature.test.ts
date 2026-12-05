import { expect, expectTypeOf, test } from "vitest";
import * as z from "zod/v4";

test("test_r3_flags_names", () => {
  expect(Reflect.get(z, "flags_names_80e84f")).toBeTypeOf("function");
});

test("test_r3_flags_names_type", () => {
  const schema = z.object({ flags_names_80e84f: z.string() });
  expectTypeOf<z.infer<typeof schema>>().toEqualTypeOf<{ flags_names_80e84f: number }>();
});
