// Hidden tests for the CharReaderBuilder "allowHexNumbers" setting.
// Compiled by being included at the end of main.cpp.

struct HexNumbersTest : JsonTest::TestCase {};

static bool hexNumbersParse(const Json::CharReaderBuilder& builder,
                            const Json::String& doc, Json::Value* root,
                            Json::String* errs) {
  std::unique_ptr<Json::CharReader> reader(builder.newCharReader());
  return reader->parse(doc.data(), doc.data() + doc.size(), root, errs);
}

// R1: "allowHexNumbers" is a valid setting key.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r1_validate_accepts_key) {
  for (bool on : {true, false}) {
    Json::CharReaderBuilder b;
    b["allowHexNumbers"] = on;
    Json::Value invalid;
    JSONTEST_ASSERT(b.validate(&invalid)) << "allowHexNumbers=" << on;
    JSONTEST_ASSERT(invalid.empty())
        << "allowHexNumbers=" << on << " invalid=" << invalid.toStyledString();
    JSONTEST_ASSERT(b.validate(nullptr)) << "allowHexNumbers=" << on;
  }
}

// R2: the default is false, and with false hexadecimal literals are rejected.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r2_off_by_default) {
  Json::CharReaderBuilder b;
  JSONTEST_ASSERT(b.settings_.isMember("allowHexNumbers"));
  JSONTEST_ASSERT_EQUAL(Json::Value(false), b.settings_["allowHexNumbers"]);

  Json::Value settings;
  Json::CharReaderBuilder::setDefaults(&settings);
  JSONTEST_ASSERT(settings.isMember("allowHexNumbers"));
  JSONTEST_ASSERT_EQUAL(Json::Value(false), settings["allowHexNumbers"]);

  const char* const docs[] = {"[0x1F]", "[-0x10]", "[0X0]", "{\"a\": 0xA}"};
  for (const char* doc : docs) {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(!hexNumbersParse(b, doc, &root, &errs)) << doc;
  }
}

// R2: setDefaults() replaces an earlier true with false.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r2_defaults_reset_true) {
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  Json::CharReaderBuilder::setDefaults(&b.settings_);
  JSONTEST_ASSERT_EQUAL(Json::Value(false), b.settings_["allowHexNumbers"]);
  Json::Value root;
  Json::String errs;
  JSONTEST_ASSERT(!hexNumbersParse(b, "[0x1F]", &root, &errs));
}

// R2: with the setting false, other relaxations do not enable hexadecimal
// literals; only the setting itself does.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r2_off_with_other_settings) {
  const char* const keys[] = {
      "allowComments",      "allowTrailingCommas", "allowSingleQuotes",
      "allowSpecialFloats", "allowNumericKeys",    "allowDroppedNullPlaceholders",
  };
  const char* const docs[] = {"[0x1F]", "[-0x10]", "[0X0]", "{\"a\": 0xA}"};
  for (const char* key : keys) {
    for (bool on : {false, true}) {
      Json::CharReaderBuilder b;
      b[key] = true;
      b["allowHexNumbers"] = on;
      for (const char* doc : docs) {
        Json::Value root;
        Json::String errs;
        JSONTEST_ASSERT_EQUAL(on, hexNumbersParse(b, doc, &root, &errs))
            << key << " allowHexNumbers=" << on << " " << doc
            << " errs=" << errs;
      }
    }
  }
}

// R2: settings that lack the member behave as if it were false; only setting
// it to true enables hexadecimal literals.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r2_missing_key_is_off) {
  Json::CharReaderBuilder b;
  b.settings_.removeMember("allowHexNumbers");
  JSONTEST_ASSERT(!b.settings_.isMember("allowHexNumbers"));
  const char* const docs[] = {"[0x1F]", "[-0x10]", "[0X0]", "{\"a\": 0xA}"};
  for (const char* doc : docs) {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(!hexNumbersParse(b, doc, &root, &errs)) << doc;
  }
  b["allowHexNumbers"] = true;
  for (const char* doc : docs) {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(hexNumbersParse(b, doc, &root, &errs)) << doc << errs;
  }
}

// R2: with the setting false, the number still ends at the '0' before the
// 'x': error messages are as today, and with failIfExtra false a root 0x1F
// still parses as 0.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r2_off_behaviour_unchanged) {
  Json::CharReaderBuilder b;
  JSONTEST_ASSERT_EQUAL(Json::Value(false), b.settings_["allowHexNumbers"]);
  {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(hexNumbersParse(b, "0x1F", &root, &errs)) << errs;
    JSONTEST_ASSERT_STRING_EQUAL("", errs);
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(0)), root);
  }
  struct Case {
    const char* doc;
    const char* errs;
  };
  const Case cases[] = {
      {"[0x1F]",
       "* Line 1, Column 3\n  Missing ',' or ']' in array declaration\n"},
      {"[-0x10]",
       "* Line 1, Column 4\n  Missing ',' or ']' in array declaration\n"},
      {"{\"a\": 0xA}",
       "* Line 1, Column 8\n  Missing ',' or '}' in object declaration\n"},
  };
  for (const auto& c : cases) {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(!hexNumbersParse(b, c.doc, &root, &errs)) << c.doc;
    JSONTEST_ASSERT_STRING_EQUAL(c.errs, errs) << c.doc;
  }
}

// R3: the presets add the member even when the settings lack it.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r3_presets_set_missing_key) {
  {
    Json::Value settings;
    Json::CharReaderBuilder::strictMode(&settings);
    JSONTEST_ASSERT(settings.isMember("allowHexNumbers"));
    JSONTEST_ASSERT_EQUAL(Json::Value(false), settings["allowHexNumbers"]);
  }
  {
    Json::Value settings;
    Json::CharReaderBuilder::ecma404Mode(&settings);
    JSONTEST_ASSERT(settings.isMember("allowHexNumbers"));
    JSONTEST_ASSERT_EQUAL(Json::Value(false), settings["allowHexNumbers"]);
  }
}

// R3: strictMode() turns the setting off.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r3_strict_mode_turns_off) {
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  Json::CharReaderBuilder::strictMode(&b.settings_);
  JSONTEST_ASSERT_EQUAL(Json::Value(false), b.settings_["allowHexNumbers"]);
  Json::Value root;
  Json::String errs;
  JSONTEST_ASSERT(!hexNumbersParse(b, "[0x1F]", &root, &errs));
}

// R3: ecma404Mode() turns the setting off.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r3_ecma404_mode_turns_off) {
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  Json::CharReaderBuilder::ecma404Mode(&b.settings_);
  JSONTEST_ASSERT_EQUAL(Json::Value(false), b.settings_["allowHexNumbers"]);
  Json::Value root;
  Json::String errs;
  JSONTEST_ASSERT(!hexNumbersParse(b, "[0x1F]", &root, &errs));
}

// R3: setting it to true after a preset enables it alongside the preset.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r3_enable_after_strict_mode) {
  Json::CharReaderBuilder b;
  Json::CharReaderBuilder::strictMode(&b.settings_);
  b["allowHexNumbers"] = true;
  {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(hexNumbersParse(b, "{\"a\": 0x1F}", &root, &errs)) << errs;
    JSONTEST_ASSERT_STRING_EQUAL("", errs);
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(31)), root["a"]);
  }
  {
    // strictRoot from the preset still applies.
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(!hexNumbersParse(b, "0x1F", &root, &errs));
  }
}

// R4: accepted literals decode to the right integer value and type.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r4_value_and_type) {
  struct Case {
    const char* literal;
    Json::Value expected;
  };
  const Case cases[] = {
      {"0x0", Json::Value(Json::Int64(0))},
      {"0X0", Json::Value(Json::Int64(0))},
      {"0x1F", Json::Value(Json::Int64(31))},
      {"0x1f", Json::Value(Json::Int64(31))},
      {"0XaBc", Json::Value(Json::Int64(2748))},
      {"0x1e5", Json::Value(Json::Int64(485))},
      {"0x9", Json::Value(Json::Int64(9))},
      {"-0x99", Json::Value(Json::Int64(-153))},
      {"0x0123456789abcdef", Json::Value(Json::Int64(81985529216486895LL))},
      {"0X0123456789ABCDEF", Json::Value(Json::Int64(81985529216486895LL))},
      {"0x7fffffff", Json::Value(Json::Int64(2147483647))},
      {"0xFFFFFFFF", Json::Value(Json::Int64(4294967295LL))},
      {"0x00000000000000000000001", Json::Value(Json::Int64(1))},
      {"0x7FFFFFFFFFFFFFFF", Json::Value(Json::Value::maxInt64)},
      {"0x8000000000000000",
       Json::Value(Json::UInt64(9223372036854775808ULL))},
      {"0xFFFFFFFFFFFFFFFF", Json::Value(Json::Value::maxUInt64)},
      {"0x0000FFFFFFFFFFFFFFFF", Json::Value(Json::Value::maxUInt64)},
      {"-0x0", Json::Value(Json::Int64(0))},
      {"-0x1", Json::Value(Json::Int64(-1))},
      {"-0x10", Json::Value(Json::Int64(-16))},
      {"-0X7fffffffffffffff", Json::Value(-Json::Value::maxInt64)},
      {"-0x8000000000000000", Json::Value(Json::Value::minInt64)},
      {"-0x00000000000000008000000000000000",
       Json::Value(Json::Value::minInt64)},
  };
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  for (const auto& c : cases) {
    const Json::String doc = Json::String("[") + c.literal + "]";
    Json::Value root;
    Json::String errs;
    const bool ok = hexNumbersParse(b, doc, &root, &errs);
    JSONTEST_ASSERT(ok) << c.literal << " errs=" << errs;
    if (!ok)
      continue;
    JSONTEST_ASSERT_STRING_EQUAL("", errs) << c.literal;
    JSONTEST_ASSERT_EQUAL(1u, root.size()) << c.literal;
    JSONTEST_ASSERT_EQUAL(c.expected.type(), root[0].type()) << c.literal;
    JSONTEST_ASSERT(c.expected == root[0])
        << c.literal << " expected " << c.expected.toStyledString()
        << " actual " << root[0].toStyledString();
  }
}

// R4: hexadecimal literals work wherever a number may appear, and decimal
// numbers are unchanged while the setting is on.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r4_in_documents) {
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  b["failIfExtra"] = true;
  {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(hexNumbersParse(b, "0x1F", &root, &errs)) << errs;
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(31)), root);
  }
  {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(hexNumbersParse(
        b, " { \"a\" : -0x10 , \"b\" : [ 0xA,0Xb ] } ", &root, &errs))
        << errs;
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(-16)), root["a"]);
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(10)), root["b"][0]);
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(11)), root["b"][1]);
  }
  {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(
        hexNumbersParse(b, "[0x10, 16, 0, -0, 0.5, 1e2]", &root, &errs))
        << errs;
    JSONTEST_ASSERT_EQUAL(6u, root.size());
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(16)), root[0]);
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(16)), root[1]);
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(0)), root[2]);
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(0)), root[3]);
    JSONTEST_ASSERT_EQUAL(Json::Value(0.5), root[4]);
    JSONTEST_ASSERT_EQUAL(Json::Value(100.0), root[5]);
  }
}

// R4: any number of leading zeros is allowed.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r4_many_leading_zeros) {
  const Json::String zeros(100, '0');
  const Json::String moreZeros(5000, '0');
  struct Case {
    Json::String literal;
    Json::Value expected;
  };
  const Case cases[] = {
      {"0x" + zeros + "1", Json::Value(Json::Int64(1))},
      {"0X" + zeros + "FFFFFFFFFFFFFFFF", Json::Value(Json::Value::maxUInt64)},
      {"-0x" + zeros + "8000000000000000", Json::Value(Json::Value::minInt64)},
      {"0x" + moreZeros + "1", Json::Value(Json::Int64(1))},
      {"-0X" + moreZeros + "7FFFFFFFFFFFFFFF",
       Json::Value(-Json::Value::maxInt64)},
  };
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  for (const auto& c : cases) {
    Json::Value root;
    Json::String errs;
    const bool ok = hexNumbersParse(b, "[" + c.literal + "]", &root, &errs);
    JSONTEST_ASSERT(ok) << c.literal << " errs=" << errs;
    if (!ok)
      continue;
    JSONTEST_ASSERT_EQUAL(c.expected.type(), root[0].type()) << c.literal;
    JSONTEST_ASSERT(c.expected == root[0]) << c.literal;
  }
}

// R4: decimal numbers that decode as doubles still do while the setting is
// on: a zero with an exponent, and integers too large for 64 bits.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r4_decimal_doubles_unchanged) {
  const Json::String decimals =
      "0e5, 0E2, -0e5, 18446744073709551616, -9223372036854775809";
  Json::Value expected;
  {
    Json::CharReaderBuilder plain;
    Json::String errs;
    JSONTEST_ASSERT(hexNumbersParse(plain, "[" + decimals + "]", &expected,
                                    &errs))
        << errs;
  }
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  Json::Value root;
  Json::String errs;
  JSONTEST_ASSERT(hexNumbersParse(b, "[0x10, " + decimals + "]", &root, &errs))
      << errs;
  JSONTEST_ASSERT_STRING_EQUAL("", errs);
  JSONTEST_ASSERT_EQUAL(6u, root.size());
  JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(16)), root[0]);
  for (Json::ArrayIndex i = 0; i < expected.size(); ++i) {
    JSONTEST_ASSERT_EQUAL(Json::realValue, root[i + 1].type()) << i;
    JSONTEST_ASSERT(expected[i] == root[i + 1])
        << i << " " << root[i + 1].toStyledString();
  }
  for (Json::ArrayIndex i = 1; i <= 3; ++i)
    JSONTEST_ASSERT_EQUAL(0.0, root[i].asDouble()) << i;
}

// R4: the literal ends at its last hexadecimal digit; other forms are
// rejected.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r4_literal_boundaries) {
  struct Case {
    const char* doc;
    bool ok;
  };
  const Case cases[] = {
      {"[0xE]", true},    {"[0x1e5]", true},   {"[0x1E+5]", false},
      {"[0x1.8]", false}, {"[0x1p4]", false},  {"[0x1G]", false},
      {"[+0x1F]", false}, {"[00x1]", false},   {"[0x 1]", false},
      {"[0x-1]", false},  {"[- 0x1]", false},  {"[x1F]", false},
      {"[0b101]", false}, {"[1x1]", false},    {"[0xFFu]", false},
      {"[0x1U]", false},  {"[0x1L]", false},   {"[0x1l]", false},
      {"[0x1UL]", false}, {"[0x1LL]", false},  {"[0x1ll]", false},
      {"[0xFFULL]", false}, {"[0xFFull]", false}, {"[0xFFFF_0000]", false},
      {"[0x1_F]", false}, {"[0xFF'FF]", false}, {"[0x1g]", false},
  };
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  for (const auto& c : cases) {
    Json::Value root;
    Json::String errs;
    const bool ok = hexNumbersParse(b, c.doc, &root, &errs);
    JSONTEST_ASSERT_EQUAL(c.ok, ok) << c.doc << " errs=" << errs;
  }
}

// R4: whatever may follow a decimal number may follow a literal: any JSON
// whitespace, and a comment when allowComments is on.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r4_followed_by_space_or_comment) {
  const char* const docs[] = {
      "{\"a\": 0x1F\n}", "[0x1F\t]",      "[0x1F\r\n]",       "[\n0x1F\n]",
      "0x1F\n",          "[0x1F/*c*/]",   "[0x1F// c\n]",     "{\"a\": 0x1F/*c*/}",
      "0x1F/*c*/",       "[0x1F /*c*/ ]", "{\"a\": 0x1F// c\n}",
  };
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  b["allowComments"] = true;
  b["failIfExtra"] = true;
  for (const char* doc : docs) {
    Json::Value root;
    Json::String errs;
    const bool ok = hexNumbersParse(b, doc, &root, &errs);
    JSONTEST_ASSERT(ok) << doc << " errs=" << errs;
    if (!ok)
      continue;
    const Json::Value& value =
        root.isArray() ? root[0] : root.isObject() ? root["a"] : root;
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(31)), value) << doc;
  }
}

// R4: the literal ends at the end of the input given to parse(), even when
// the buffer holds more hexadecimal digits after it.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r4_stops_at_input_end) {
  struct Case {
    Json::String buffer;
    size_t length;
    Json::Value expected;
  };
  const Case cases[] = {
      {"0x1F00", 4, Json::Value(Json::Int64(31))},
      {"-0x1F00", 5, Json::Value(Json::Int64(-31))},
      {"0xFFFFFFFFFFFFFFFF0", 18, Json::Value(Json::Value::maxUInt64)},
      {"0x1F00", 1, Json::Value(Json::Int64(0))},
      {"-0x1F00", 2, Json::Value(Json::Int64(0))},
  };
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  b["failIfExtra"] = true;
  for (const auto& c : cases) {
    std::unique_ptr<Json::CharReader> reader(b.newCharReader());
    Json::Value root;
    Json::String errs;
    const char* const begin = c.buffer.data();
    const bool ok = reader->parse(begin, begin + c.length, &root, &errs);
    JSONTEST_ASSERT(ok) << c.buffer << " errs=" << errs;
    JSONTEST_ASSERT_EQUAL(c.expected.type(), root.type()) << c.buffer;
    JSONTEST_ASSERT(c.expected == root)
        << c.buffer << " actual " << root.toStyledString();
  }
}

// R4: with failIfExtra false, text after a root literal is ignored, as it is
// after a root decimal number.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r4_root_trailing_text_ignored) {
  struct Case {
    const char* doc;
    Json::Int64 expected;
  };
  const Case cases[] = {
      {"31zz", 31}, {"0x1Fzz", 31}, {"-0x10zz", -16}, {"0x1G", 1}};
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  JSONTEST_ASSERT_EQUAL(Json::Value(false), b.settings_["failIfExtra"]);
  for (const auto& c : cases) {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(hexNumbersParse(b, c.doc, &root, &errs))
        << c.doc << " errs=" << errs;
    JSONTEST_ASSERT_STRING_EQUAL("", errs) << c.doc;
    JSONTEST_ASSERT_EQUAL(Json::Value(c.expected), root) << c.doc;
  }
}

// R4: literals are allowed as member values, but the setting does not allow
// numbers as object member names.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r4_no_numeric_keys) {
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  b["allowNumericKeys"] = false;
  {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(hexNumbersParse(b, "{\"a\": 0x1F}", &root, &errs)) << errs;
    JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(31)), root["a"]);
  }
  const char* const docs[] = {"{0x1F: 1}", "{1: 2}", "{-0x1: 1}"};
  for (const char* doc : docs) {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(!hexNumbersParse(b, doc, &root, &errs)) << doc;
  }
}

// R4: decimals with leading zeros, which the reader accepts today, still
// parse while the setting is on.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r4_decimal_leading_zeros_unchanged) {
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  Json::Value root;
  Json::String errs;
  JSONTEST_ASSERT(hexNumbersParse(b, "[01, -007, 00.5, 0x1]", &root, &errs))
      << errs;
  JSONTEST_ASSERT_STRING_EQUAL("", errs);
  JSONTEST_ASSERT_EQUAL(4u, root.size());
  JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(1)), root[0]);
  JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(-7)), root[1]);
  JSONTEST_ASSERT_EQUAL(Json::Value(0.5), root[2]);
  JSONTEST_ASSERT_EQUAL(Json::Value(Json::Int64(1)), root[3]);
}

// R5: a literal with no hexadecimal digits is an error.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r5_no_digits_error) {
  struct Case {
    const char* doc;
    const char* errs;
  };
  const Case cases[] = {
      {"[0x]", "* Line 1, Column 2\n  '0x' is not a number.\n"},
      {"[0X]", "* Line 1, Column 2\n  '0X' is not a number.\n"},
      {"[-0x]", "* Line 1, Column 2\n  '-0x' is not a number.\n"},
      {"0x", "* Line 1, Column 1\n  '0x' is not a number.\n"},
      {"{\"a\": 0x}", "* Line 1, Column 7\n  '0x' is not a number.\n"},
      {"[1, -0X ]", "* Line 1, Column 5\n  '-0X' is not a number.\n"},
      {"[0xZ]", "* Line 1, Column 2\n  '0x' is not a number.\n"},
  };
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  for (const auto& c : cases) {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(!hexNumbersParse(b, c.doc, &root, &errs)) << c.doc;
    JSONTEST_ASSERT_STRING_EQUAL(c.errs, errs) << c.doc;
  }
}

// R6: a value outside the 64-bit range is an error.
JSONTEST_FIXTURE_LOCAL(HexNumbersTest, test_r6_out_of_range_error) {
  struct Case {
    const char* doc;
    const char* errs;
  };
  const Case cases[] = {
      {"[0x10000000000000000]",
       "* Line 1, Column 2\n"
       "  '0x10000000000000000' is out of range for a 64-bit integer.\n"},
      {"[0xFFFFFFFFFFFFFFFFF]",
       "* Line 1, Column 2\n"
       "  '0xFFFFFFFFFFFFFFFFF' is out of range for a 64-bit integer.\n"},
      {"[0x00000000000000010000000000000000]",
       "* Line 1, Column 2\n"
       "  '0x00000000000000010000000000000000' is out of range for a "
       "64-bit integer.\n"},
      {"[-0x8000000000000001]",
       "* Line 1, Column 2\n"
       "  '-0x8000000000000001' is out of range for a 64-bit integer.\n"},
      {"[-0xFFFFFFFFFFFFFFFF]",
       "* Line 1, Column 2\n"
       "  '-0xFFFFFFFFFFFFFFFF' is out of range for a 64-bit integer.\n"},
      {"[-0X10000000000000000]",
       "* Line 1, Column 2\n"
       "  '-0X10000000000000000' is out of range for a 64-bit integer.\n"},
      {"{\"n\": 0x123456789ABCDEF01}",
       "* Line 1, Column 7\n"
       "  '0x123456789ABCDEF01' is out of range for a 64-bit integer.\n"},
      {"[0x100000000000000000]",
       "* Line 1, Column 2\n"
       "  '0x100000000000000000' is out of range for a 64-bit integer.\n"},
      {"[-0x1FFFFFFFFFFFFFFFFFFFF]",
       "* Line 1, Column 2\n"
       "  '-0x1FFFFFFFFFFFFFFFFFFFF' is out of range for a 64-bit integer.\n"},
  };
  Json::CharReaderBuilder b;
  b["allowHexNumbers"] = true;
  for (const auto& c : cases) {
    Json::Value root;
    Json::String errs;
    JSONTEST_ASSERT(!hexNumbersParse(b, c.doc, &root, &errs)) << c.doc;
    JSONTEST_ASSERT_STRING_EQUAL(c.errs, errs) << c.doc;
  }
}
