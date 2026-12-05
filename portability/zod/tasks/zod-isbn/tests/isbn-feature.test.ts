import { expect, expectTypeOf, test } from "vitest";
import * as z from "zod/v4";

const VALID_10 = ["0306406152", "080442957X", "1566199093", "0198526636"];
const VALID_13 = ["9780306406157", "9783161484100", "9791090636071", "9781566199094"];
const BAD_CHARACTERS = [
  "978 0 306 40615 7",
  " 9780306406157",
  "9780306406157 ",
  "9780306406157\n",
  "9780306406157\n0306406152",
  "9780306406157\n9780306406157",
  "080442957x",
  "08044295X7",
  "X804429570",
  "X00000000X",
  "0X00000009",
  "978030640615X",
  "ISBN 9780306406157",
  "ISBN9780306406157",
  "ISBN: 0306406152",
  "ISBN:9780306406157",
  "ISBN-10: 0306406152",
  "ISBN-13: 978-0-306-40615-7",
  "978.0.306.40615.7",
  "978–0–306–40615–7",
  "0–306–40615–2",
  "978‐0‐306‐40615‐7",
  "978‑0‑306‑40615‑7",
  "978−0−306−40615−7",
  "978_0306406157",
  "+0306406152",
  "９７８０３０６４０６１５７",
  "978­0306406157",
  "9780306406157​",
];

function accepted(schema: z.ZodType, inputs: string[]): string[] {
  return inputs.filter((s) => !schema.safeParse(s).success);
}

function rejected(schema: z.ZodType, inputs: string[]): string[] {
  return inputs.filter((s) => schema.safeParse(s).success);
}

test("test_r1_factory_returns_zod_isbn", () => {
  const schema = z.isbn();
  expect(schema).toBeInstanceOf(z.ZodISBN);
  expect(z.isbn({ version: 10 })).toBeInstanceOf(z.ZodISBN);
  expectTypeOf(schema).toEqualTypeOf<z.ZodISBN>();
  expectTypeOf(z.isbn({ version: 13 })).toEqualTypeOf<z.ZodISBN>();
});

test("test_r1_static_types", () => {
  const schema = z.isbn({ version: 10 });
  expectTypeOf<z.output<typeof schema>>().toEqualTypeOf<string>();
  expectTypeOf<z.input<typeof schema>>().toEqualTypeOf<string>();
  expectTypeOf(z.isbn).toBeCallableWith({ version: 10 });
  expectTypeOf(z.isbn).toBeCallableWith({ version: 13 });
  expectTypeOf(z.isbn).toBeCallableWith({ version: undefined });
  // @ts-expect-error version is 10 or 13
  expectTypeOf(z.isbn).toBeCallableWith({ version: 11 });
  // @ts-expect-error null is not a version
  expectTypeOf(z.isbn).toBeCallableWith({ version: null });
  expect(schema.parse("0306406152")).toBe("0306406152");
});

test("test_r1_error_message_param", () => {
  expect(z.isbn("Bad ISBN").safeParse("9780306406158").error?.issues[0]?.message).toBe("Bad ISBN");
  expect(z.isbn({ error: "Bad ISBN", version: 13 }).safeParse("0306406152").error?.issues[0]?.message).toBe("Bad ISBN");
  expect(z.isbn({ message: "Bad ISBN" }).safeParse("0306406153").error?.issues[0]?.message).toBe("Bad ISBN");
});

test("test_r1_abort_param", () => {
  const failures: string[] = [];
  for (const [version, input] of [
    [undefined, "9780306406158"],
    [undefined, "9770306406158"],
    [undefined, "not an isbn"],
    [undefined, "978--0306406157"],
    [undefined, "030640615"],
    [13, "0306406152"],
    [10, "9780306406157"],
  ] as const) {
    const issues = (schema: z.ZodType) => schema.safeParse(input).error?.issues.length;
    if (issues(z.isbn({ version }).refine(() => false)) !== 2) failures.push(`${input} (version ${version}): later check should run without abort`);
    if (issues(z.isbn({ version, abort: true }).refine(() => false)) !== 1) failures.push(`${input} (version ${version}): later check ran despite abort`);
  }
  expect(failures).toEqual([]);
});

test("test_r2_accepts_valid_isbn10", () => {
  expect(accepted(z.isbn(), [...VALID_10, "0306406160", "0-306-40616-0", "0000000000"]), "valid ISBN-10 rejected").toEqual(
    []
  );
});

test("test_r2_rejects_wrong_isbn10_check_digit", () => {
  const wrong = ["0306406153", "0306406150", "030640615X", "0804429579", "0804429570", "1566199090", "0198526630"];
  expect(rejected(z.isbn(), wrong), "ISBN-10 with wrong check digit accepted").toEqual([]);
});

test("test_r3_accepts_valid_isbn13", () => {
  expect(accepted(z.isbn(), VALID_13), "valid ISBN-13 rejected").toEqual([]);
});

test("test_r3_rejects_wrong_isbn13_check_digit", () => {
  const wrong = ["9780306406158", "9780306406150", "9783161484101", "9791090636070", "9781566199090"];
  expect(rejected(z.isbn(), wrong), "ISBN-13 with wrong check digit accepted").toEqual([]);
});

test("test_r3_compiled_schema_rejects_wrong_check_digit", () => {
  const compiled = z.compile(z.isbn());
  expect(accepted(compiled, VALID_13), "compiled schema rejected a valid ISBN-13").toEqual([]);
  expect(rejected(compiled, ["9780306406158", "9783161484101"]), "compiled schema accepted a wrong check digit").toEqual([]);
});

test("test_r4_rejects_isbn13_without_bookland_prefix", () => {
  // every one of these has a correct 13-digit check digit
  const wrongPrefix = [
    "9770306406158",
    "0000000000000",
    "1234567890128",
    "9800306406152",
    "977-0-306-40615-8",
    "9700000000000",
    "9760000000004",
    "9880000000009",
    "9980000000006",
  ];
  const schema = z.isbn();
  expect(rejected(schema, wrongPrefix), "13 digits without 978/979 accepted").toEqual([]);
  expect(accepted(schema, ["9780306406157", "9791090636071", "9790000000001"]), "978/979 prefix rejected").toEqual([]);
});

test("test_r4_compiled_schema_rejects_wrong_prefix", () => {
  for (const version of [undefined, 13] as const) {
    const compiled = z.compile(z.isbn({ version }));
    expect(rejected(compiled, ["9770306406158", "0000000000000", "1234567890128", "977-0-306-40615-8"]), `compiled version ${version} accepted a wrong prefix`).toEqual([]);
    expect(accepted(compiled, ["9780306406157", "9791090636071"]), `compiled version ${version} rejected 978/979`).toEqual([]);
  }
});

test("test_r5_accepts_hyphens_between_characters", () => {
  const hyphenated = [
    "0-306-40615-2",
    "0-8044-2957-X",
    "080442957-X",
    "978-0-306-40615-7",
    "978-0306406157",
    "979-10-90636-07-1",
    "9-7-8-0-3-0-6-4-0-6-1-5-7",
    "1-5-6-6-1-9-9-0-9-3",
  ];
  expect(accepted(z.isbn(), hyphenated), "hyphenated ISBN rejected").toEqual([]);
});

test("test_r5_rejects_misplaced_hyphens", () => {
  const bad = [
    "-9780306406157",
    "9780306406157-",
    "978--0306406157",
    "-0306406152",
    "0306406152-",
    "0-306--40615-2",
    "080442957--X",
    "-",
    "--",
  ];
  expect(rejected(z.isbn(), bad), "misplaced hyphen accepted").toEqual([]);
});

test("test_r5_hyphen_rules_per_version", () => {
  const v10 = z.isbn({ version: 10 });
  const v13 = z.isbn({ version: 13 });
  expect(accepted(v10, ["0-306-40615-2", "080442957-X", "1-5-6-6-1-9-9-0-9-3"]), "version 10 rejected hyphens").toEqual([]);
  expect(
    rejected(v10, ["030640615--2", "080442957--X", "-0306406152", "0306406152-", "0-306--40615-2"]),
    "version 10 accepted misplaced hyphen"
  ).toEqual([]);
  expect(accepted(v13, ["9-7-8-0-3-0-6-4-0-6-1-5-7", "97-80306406157", "978-0-306-40615-7"]), "version 13 rejected hyphens").toEqual(
    []
  );
  expect(
    rejected(v13, ["9780306406157-", "-9780306406157", "978--0306406157", "978030640615--7"]),
    "version 13 accepted misplaced hyphen"
  ).toEqual([]);
});

test("test_r6_rejects_other_characters", () => {
  expect(rejected(z.isbn(), BAD_CHARACTERS), "string with a disallowed character accepted").toEqual([]);
});

test("test_r6_rejects_wrong_lengths", () => {
  const bad = ["", "030640615", "03064061520", "0306406152X", "978030640615", "97803064061570", "978-0-306-40615"];
  expect(rejected(z.isbn(), bad), "string of the wrong length accepted").toEqual([]);
});

test("test_r6_character_and_length_rules_per_version", () => {
  const v10 = [
    ...BAD_CHARACTERS,
    "03064061520",
    "0306406152 ",
    " 0306406152",
    "0306406152\n",
    "X-0000-0000-X",
    "0306406152X",
  ];
  const v13 = [...BAD_CHARACTERS, "97803064061570", "9780306406157X"];
  expect(rejected(z.isbn({ version: 10 }), v10), "version 10 accepted a bad character or length").toEqual([]);
  expect(rejected(z.isbn({ version: 13 }), v13), "version 13 accepted a bad character or length").toEqual([]);
});

test("test_r7_returns_input_unchanged", () => {
  const inputs = ["978-0-306-40615-7", "0-8044-2957-X", "9-7-8-0-3-0-6-4-0-6-1-5-7", "9780306406157", "080442957X"];
  const changed = inputs.filter((s) => z.isbn().parse(s) !== s);
  expect(changed, "parse changed its input").toEqual([]);
  expect(z.isbn({ version: 13 }).parse("978-0-306-40615-7")).toBe("978-0-306-40615-7");
  expect(z.isbn({ version: 10 }).parse("0-8044-2957-X")).toBe("0-8044-2957-X");
});

test("test_r7_compiled_returns_input_unchanged", () => {
  const compiled = z.compile(z.isbn());
  const inputs = ["978-0-306-40615-7", "0-8044-2957-X", "9-7-8-0-3-0-6-4-0-6-1-5-7", "9780306406157", "080442957X"];
  expect(inputs.filter((s) => compiled.parse(s) !== s), "compiled parse changed its input").toEqual([]);
  expect(z.compile(z.isbn({ version: 13 })).parse("978-0-306-40615-7")).toBe("978-0-306-40615-7");
  expect(z.compile(z.isbn({ version: 10 })).parse("0-8044-2957-X")).toBe("0-8044-2957-X");
});

test("test_r8_single_invalid_format_issue", () => {
  const failures: string[] = [];
  for (const input of [
    "9780306406158",
    "not an isbn",
    "978--0306406157",
    "",
    "9770306406158",
    "080442957x",
    "030640615",
    "978-0-306",
    "ISBN-13: 978-0-306-40615-7",
    "0".repeat(30),
    "978-0-306-40615-7".repeat(20),
  ]) {
    const result = z.isbn().safeParse(input);
    if (result.success) {
      failures.push(`${JSON.stringify(input)}: accepted`);
      continue;
    }
    const issues = result.error.issues;
    const issue = issues[0] as any;
    if (
      issues.length !== 1 ||
      issue.code !== "invalid_format" ||
      issue.format !== "isbn" ||
      issue.path.length !== 0
    ) {
      failures.push(`${JSON.stringify(input)}: ${JSON.stringify(issues)}`);
    }
  }
  expect(failures, "unexpected issues").toEqual([]);
});

test("test_r9_version_10_only_accepts_isbn10", () => {
  const schema = z.isbn({ version: 10 });
  expect(accepted(schema, [...VALID_10, "0-306-40615-2", "0-8044-2957-X"]), "valid ISBN-10 rejected").toEqual([]);
  expect(
    rejected(schema, [...VALID_13, "978-0-306-40615-7", "0306406153", "080442957x"]),
    "non ISBN-10 accepted"
  ).toEqual([]);
  const result = schema.safeParse("9780306406157");
  expect(result.success).toBe(false);
  expect(result.error?.issues).toMatchObject([{ code: "invalid_format", format: "isbn" }]);
});

test("test_r9_version_13_only_accepts_isbn13", () => {
  const schema = z.isbn({ version: 13 });
  expect(accepted(schema, [...VALID_13, "978-0-306-40615-7"]), "valid ISBN-13 rejected").toEqual([]);
  expect(
    rejected(schema, [...VALID_10, "0-306-40615-2", "9780306406158", "9770306406158"]),
    "non ISBN-13 accepted"
  ).toEqual([]);
  const result = schema.safeParse("0306406152");
  expect(result.success).toBe(false);
  expect(result.error?.issues).toMatchObject([{ code: "invalid_format", format: "isbn" }]);
});

test("test_r9_version_undefined_accepts_both", () => {
  const schema = z.isbn({ version: undefined });
  expect(accepted(schema, [...VALID_10, ...VALID_13]), "valid ISBN rejected").toEqual([]);
  expect(rejected(schema, ["0306406153", "9780306406158"]), "invalid ISBN accepted").toEqual([]);
});

test("test_r9_compiled_schema_respects_version", () => {
  const v10 = z.compile(z.isbn({ version: 10 }));
  const v13 = z.compile(z.isbn({ version: 13 }));
  expect(accepted(v10, VALID_10), "compiled version 10 rejected ISBN-10").toEqual([]);
  expect(rejected(v10, [...VALID_13, "978-0-306-40615-7"]), "compiled version 10 accepted ISBN-13").toEqual([]);
  expect(accepted(v13, VALID_13), "compiled version 13 rejected ISBN-13").toEqual([]);
  expect(rejected(v13, [...VALID_10, "0-306-40615-2"]), "compiled version 13 accepted ISBN-10").toEqual([]);
});

test("test_r10_invalid_version_throws", () => {
  const failures: string[] = [];
  for (const version of [11, 0, 12, "10", "13", null] as any[]) {
    let message: string | undefined;
    try {
      z.isbn({ version });
      message = "<no error>";
    } catch (err) {
      message = err instanceof Error ? err.message : `non-Error ${String(err)}`;
    }
    if (message !== `Invalid ISBN version: ${version}`) failures.push(`${JSON.stringify(version)}: ${message}`);
  }
  expect(failures, "wrong construction error").toEqual([]);
});

test("test_r11_to_json_schema_format", () => {
  for (const schema of [z.isbn(), z.isbn({ version: 10 }), z.isbn({ version: 13 })]) {
    const json = z.toJSONSchema(schema) as Record<string, unknown>;
    expect(json.type).toBe("string");
    expect(json.format).toBe("isbn");
    expect(typeof json.pattern).toBe("string");
  }
});

test("test_r11_to_json_schema_pattern_shape", () => {
  const pattern = new RegExp((z.toJSONSchema(z.isbn()) as { pattern: string }).pattern);
  const match = [
    "0306406152",
    "0-8044-2957-X",
    "978-0-306-40615-7",
    "9780306406157",
    "0306406153",
    "9780306406158",
    "0000000000000",
    "9770306406158",
  ];
  const noMatch = [
    "",
    "978 0306406157",
    "080442957x",
    "978--0306406157",
    "-0306406152",
    "0306406152-",
    "030640615",
    "978030640615",
    "97803064061570",
    "ISBN 9780306406157",
    "9780306406157 ",
    "978030640615X",
    "03064061520",
    "0306406152X",
    ...BAD_CHARACTERS,
  ];
  const failures = [
    ...match.filter((s) => !pattern.test(s)).map((s) => `should match ${JSON.stringify(s)}`),
    ...noMatch.filter((s) => pattern.test(s)).map((s) => `should not match ${JSON.stringify(s)}`),
  ];
  for (let n = 1; n <= 20; n++) {
    if (pattern.test("0".repeat(n)) !== (n === 10 || n === 13)) failures.push(`wrong answer for ${n} digits`);
    if (pattern.test(`${"0".repeat(n - 1)}X`) !== (n === 10)) failures.push(`wrong answer for ${n} characters ending in X`);
  }
  expect(failures).toEqual([]);
});

test("test_r11_to_json_schema_pattern_per_version", () => {
  const p10 = new RegExp((z.toJSONSchema(z.isbn({ version: 10 })) as { pattern: string }).pattern);
  const p13 = new RegExp((z.toJSONSchema(z.isbn({ version: 13 })) as { pattern: string }).pattern);
  const failures: string[] = [];
  for (const s of ["0306406152", "0-8044-2957-X"]) {
    if (!p10.test(s)) failures.push(`version 10 should match ${s}`);
    if (p13.test(s)) failures.push(`version 13 should not match ${s}`);
  }
  for (const s of ["9780306406157", "978-0-306-40615-7", "9-7-8-0-3-0-6-4-0-6-1-5-7", "0000000000000", "9770306406158"]) {
    if (!p13.test(s)) failures.push(`version 13 should match ${s}`);
    if (p10.test(s)) failures.push(`version 10 should not match ${s}`);
  }
  for (const s of [
    "030640615--2",
    "0306406152-",
    "-0306406152",
    "03064061520",
    "0306406152 ",
    "080442957x",
    "030640615",
    "030640615-",
  ]) {
    if (p10.test(s)) failures.push(`version 10 should not match ${s}`);
  }
  for (const s of [
    "978030640615X",
    "9780306406157-",
    "978--0306406157",
    "97803064061570",
    "9780306406157 ",
    "978030640615",
    "978030640615-",
  ]) {
    if (p13.test(s)) failures.push(`version 13 should not match ${s}`);
  }
  for (const s of BAD_CHARACTERS) {
    if (p10.test(s)) failures.push(`version 10 should not match ${JSON.stringify(s)}`);
    if (p13.test(s)) failures.push(`version 13 should not match ${JSON.stringify(s)}`);
  }
  for (let n = 1; n <= 20; n++) {
    if (p10.test("0".repeat(n)) !== (n === 10)) failures.push(`version 10 wrong answer for ${n} digits`);
    if (p13.test("0".repeat(n)) !== (n === 13)) failures.push(`version 13 wrong answer for ${n} digits`);
  }
  expect(failures).toEqual([]);
});

test("test_r11_pattern_kept_with_other_string_checks", () => {
  for (const version of [undefined, 10, 13] as const) {
    const direct = z.toJSONSchema(z.isbn({ version })) as Record<string, unknown>;
    expect(typeof direct.pattern).toBe("string");
    expect(z.toJSONSchema(z.string().check(z.isbn({ version }))), `z.string().check(z.isbn({ version: ${version} }))`).toMatchObject({
      type: "string",
      format: "isbn",
      pattern: direct.pattern,
    });
    expect(z.toJSONSchema(z.isbn({ version }).max(17)), `z.isbn({ version: ${version} }).max(17)`).toMatchObject({
      type: "string",
      format: "isbn",
      pattern: direct.pattern,
      maxLength: 17,
    });
  }
});

test("test_r12_from_json_schema_format_isbn", () => {
  const schema = z.fromJSONSchema({ type: "string", format: "isbn" });
  expect(accepted(schema, ["978-0-306-40615-7", "080442957X", ...VALID_13]), "valid ISBN rejected").toEqual([]);
  expect(
    rejected(schema, ["9780306406158", "0306406153", "9770306406158", "978--0306406157", " 9780306406157 ", "0306406152\n", "080442957x", "0-8044-2957-x"]),
    "invalid ISBN accepted"
  ).toEqual([]);
});

test("test_r12_round_trip_keeps_version", () => {
  const v13 = z.fromJSONSchema(z.toJSONSchema(z.isbn({ version: 13 })));
  expect(accepted(v13, ["9780306406157", "978-0-306-40615-7"]), "version 13 round trip rejected ISBN-13").toEqual([]);
  expect(rejected(v13, ["0306406152", "9780306406158"]), "version 13 round trip accepted").toEqual([]);
  const v10 = z.fromJSONSchema(z.toJSONSchema(z.isbn({ version: 10 })));
  expect(accepted(v10, ["0306406152", "080442957X"]), "version 10 round trip rejected ISBN-10").toEqual([]);
  expect(rejected(v10, ["9780306406157", "0306406153"]), "version 10 round trip accepted").toEqual([]);
});
