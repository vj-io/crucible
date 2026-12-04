// Tests for Json::parseQuotedString, the inverse of Json::valueToQuotedString.
// Included at the end of main.cpp.

struct ParseQuotedStringFeatureTest : JsonTest::TestCase {};

// Printable form of a byte string for failure messages: bytes outside
// 0x20..0x7E are shown as <hh>.
static Json::String pqsShow(const Json::String& bytes) {
  static const char digits[] = "0123456789abcdef";
  Json::String shown;
  for (char ch : bytes) {
    const auto c = static_cast<unsigned char>(ch);
    if (c >= 0x20 && c < 0x7F) {
      shown += ch;
    } else {
      shown += '<';
      shown += digits[c >> 4];
      shown += digits[c & 0x0F];
      shown += '>';
    }
  }
  return shown;
}

struct PqsDecodeCase {
  Json::String literal;
  Json::String expected;
};

// R1: a literal without backslashes decodes to the bytes between the quotes.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest, test_r1_plain_literal) {
  const PqsDecodeCase cases[] = {
      {R"("abc")", "abc"},
      {R"("hello world")", "hello world"},
      {R"("a/b")", "a/b"},
      {R"("123")", "123"},
      {R"("{}[],:")", "{}[],:"},
      {R"("it's")", "it's"},
  };
  for (const auto& c : cases) {
    Json::String decoded;
    JSONTEST_ASSERT(Json::parseQuotedString(c.literal, decoded))
        << pqsShow(c.literal);
    JSONTEST_ASSERT(decoded == c.expected)
        << pqsShow(c.literal) << " -> " << pqsShow(decoded);
  }
}

JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest, test_r1_empty_literal) {
  Json::String decoded;
  JSONTEST_ASSERT(Json::parseQuotedString("\"\"", decoded));
  JSONTEST_ASSERT_EQUAL(0u, decoded.size());
}

JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest, test_r1_long_literal) {
  const Json::String inner(100000, 'x');
  Json::String decoded;
  JSONTEST_ASSERT(Json::parseQuotedString("\"" + inner + "\"", decoded));
  JSONTEST_ASSERT(decoded == inner) << decoded.size();
}

// R2: the input must be one literal, opening and closing quote included.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r2_rejects_missing_quotes) {
  const Json::String cases[] = {
      "",          "\"",        "abc",       "'abc'",
      "\"abc",     "abc\"",     "\"abc'",    "'abc\"",
  };
  for (const auto& literal : cases) {
    Json::String decoded;
    JSONTEST_ASSERT(!Json::parseQuotedString(literal, decoded))
        << pqsShow(literal);
  }
}

JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r2_rejects_text_outside_literal) {
  const Json::String cases[] = {
      " \"abc\"",   "\"abc\" ",    "\"abc\"\n",     "\t\"abc\"",
      "x\"abc\"",   "\"a\"b\"",    "\"a\"\"b\"",    "\"a\" \"b\"",
      "\"\"\"",     "\"\"\"\"",    "\"\"x\"\"",
      "\"abc\"\r",  "\xEF\xBB\xBF\"abc\"",
      Json::String("\"abc\"\0", 6),  Json::String("\"abc\"\0x\"", 8),
      "\n\"abc\"",  "\r\"abc\"",   "\r\n\"abc\"",
      R"("a\\"b")", R"("\\"")",
  };
  for (const auto& literal : cases) {
    Json::String decoded;
    JSONTEST_ASSERT(!Json::parseQuotedString(literal, decoded))
        << pqsShow(literal);
  }
}

// R2: one extra byte of any value before or after a valid literal.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r2_rejects_any_byte_around_literal) {
  for (unsigned int b = 0x00; b <= 0xFF; ++b) {
    const Json::String byte(1, static_cast<char>(b));
    const Json::String before = byte + "\"abc\"";
    const Json::String after = "\"abc\"" + byte;
    Json::String decoded;
    JSONTEST_ASSERT(!Json::parseQuotedString(before, decoded))
        << pqsShow(before);
    JSONTEST_ASSERT(!Json::parseQuotedString(after, decoded)) << pqsShow(after);
  }
}

JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r2_rejects_escaped_closing_quote) {
  const Json::String cases[] = {
      R"("abc\")",
      R"("\")",
      R"("\\\")",
  };
  for (const auto& literal : cases) {
    Json::String decoded;
    JSONTEST_ASSERT(!Json::parseQuotedString(literal, decoded))
        << pqsShow(literal);
  }
}

// R3: bytes 0x20..0xFF other than '"' and '\' are copied unchanged.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r3_copies_every_other_byte) {
  for (unsigned int b = 0x20; b <= 0xFF; ++b) {
    if (b == 0x22 || b == 0x5C) // '"' and '\'
      continue;
    const Json::String byte(1, static_cast<char>(b));
    const Json::String literal = "\"" + byte + "\"";
    Json::String decoded;
    JSONTEST_ASSERT(Json::parseQuotedString(literal, decoded))
        << pqsShow(literal);
    JSONTEST_ASSERT(decoded == byte)
        << pqsShow(literal) << " -> " << pqsShow(decoded);
  }
}

JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r3_copies_utf8_without_validation) {
  const Json::String cases[] = {
      "caf\xc3\xa9",        // valid two-byte sequence
      "\xe2\x82\xac",       // valid three-byte sequence
      "\xf0\x9f\x98\x80",   // valid four-byte sequence
      "\xff\xfe",           // never valid in UTF-8
      "\xc3",               // truncated sequence
      "\x80",               // lone continuation byte
      "\xed\xa0\x80",       // encoded surrogate
      "\xc0\xaf",           // overlong encoding
      "\xc0\x80",           // overlong NUL
      "\xef\xbb\xbf",       // byte-order mark
      "\xef\xbb\xbf"
      "abc",                // byte-order mark first
      "a\xe2\x80\xa8"
      "b\xe2\x80\xa9",      // U+2028 and U+2029
  };
  for (const auto& inner : cases) {
    const Json::String literal = "\"" + inner + "\"";
    Json::String decoded;
    JSONTEST_ASSERT(Json::parseQuotedString(literal, decoded))
        << pqsShow(literal);
    JSONTEST_ASSERT(decoded == inner)
        << pqsShow(literal) << " -> " << pqsShow(decoded);
  }
}

// R3: every sequence of three bytes 0x80..0xFF is copied, whatever it
// encodes (C1 controls, noncharacters, overlong forms, beyond U+10FFFF).
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r3_copies_every_high_byte_triple) {
  for (unsigned int a = 0x80; a <= 0xFF; ++a) {
    Json::String inner;
    for (unsigned int b = 0x80; b <= 0xFF; ++b) {
      for (unsigned int c = 0x80; c <= 0xFF; ++c) {
        inner += static_cast<char>(a);
        inner += static_cast<char>(b);
        inner += static_cast<char>(c);
      }
    }
    Json::String decoded;
    const bool ok = Json::parseQuotedString("\"" + inner + "\"", decoded) &&
                    decoded == inner;
    JSONTEST_ASSERT(ok) << "first byte "
                        << pqsShow(Json::String(1, static_cast<char>(a)));
    if (!ok)
      break;
  }
}

// R4: a raw byte 0x00..0x1F anywhere inside the literal is rejected.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r4_rejects_raw_control_characters) {
  for (unsigned int b = 0x00; b < 0x20; ++b) {
    const Json::String byte(1, static_cast<char>(b));
    const Json::String alone = "\"" + byte + "\"";
    const Json::String inside = "\"a" + byte + "b\"";
    Json::String decoded;
    JSONTEST_ASSERT(!Json::parseQuotedString(alone, decoded)) << pqsShow(alone);
    JSONTEST_ASSERT(!Json::parseQuotedString(inside, decoded))
        << pqsShow(inside);
  }
}

// R5: the eight two-character escapes.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest, test_r5_short_escapes) {
  const PqsDecodeCase cases[] = {
      {R"("\"")", "\""},
      {R"("\\")", "\\"},
      {R"("\/")", "/"},
      {R"("\b")", "\b"},
      {R"("\f")", "\f"},
      {R"("\n")", "\n"},
      {R"("\r")", "\r"},
      {R"("\t")", "\t"},
      {R"("a\tb\nc")", "a\tb\nc"},
      {R"("\\\\")", "\\\\"},
      {R"("\"\\\/")", "\"\\/"},
      {R"("say \"hi\"")", "say \"hi\""},
  };
  for (const auto& c : cases) {
    Json::String decoded;
    JSONTEST_ASSERT(Json::parseQuotedString(c.literal, decoded))
        << pqsShow(c.literal);
    JSONTEST_ASSERT(decoded == c.expected)
        << pqsShow(c.literal) << " -> " << pqsShow(decoded);
  }
}

// R6: a backslash followed by anything else is rejected.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r6_rejects_unknown_escapes) {
  const Json::String cases[] = {
      R"("\a")",    R"("\v")",     R"("\'")",     R"("\0")",
      R"("\x41")",  R"("\U0041")", R"("\N")",     R"("\B")",
      R"("\T")",    R"("\F")",     R"("\R")",     R"("\ ")",
      R"("\e")",    R"("\%")",     R"("ok\q")",   "\"\\\xc3\xa9\"",
      R"("\?")",    "\"a\\\nb\"",  "\"a\\\r\nb\"",
      "\"a\\\tb\"", "\"\\\t\"",    R"("\U0001F600")", R"("\U00000041")",
  };
  for (const auto& literal : cases) {
    Json::String decoded;
    JSONTEST_ASSERT(!Json::parseQuotedString(literal, decoded))
        << pqsShow(literal);
  }
}

// R6: every byte after a backslash other than the escape letters, followed
// by text that would complete a \u escape.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r6_rejects_every_other_escape_byte) {
  const Json::String valid = "\"\\/bfnrtu";
  for (unsigned int b = 0x00; b <= 0xFF; ++b) {
    if (valid.find(static_cast<char>(b)) != Json::String::npos)
      continue;
    const Json::String literal =
        "\"\\" + Json::String(1, static_cast<char>(b)) + "0041\"";
    Json::String decoded;
    JSONTEST_ASSERT(!Json::parseQuotedString(literal, decoded))
        << pqsShow(literal);
  }
}

// R7: \uXXXX outside the surrogate range becomes the UTF-8 encoding.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest, test_r7_bmp_escapes) {
  const PqsDecodeCase cases[] = {
      {R"("\u0041")", "A"},
      {R"("\u007f")", "\x7f"},
      {R"("\u0080")", "\xc2\x80"},
      {R"("\u00e9")", "\xc3\xa9"},
      {R"("\u07FF")", "\xdf\xbf"},
      {R"("\u0800")", "\xe0\xa0\x80"},
      {R"("\u20AC")", "\xe2\x82\xac"},
      {R"("\uD7FF")", "\xed\x9f\xbf"},
      {R"("\uE000")", "\xee\x80\x80"},
      {R"("\uFFFF")", "\xef\xbf\xbf"},
      {R"("\u0022")", "\""},
      {R"("\u005C")", "\\"},
      {R"("\u001f")", "\x1f"},
      {R"("\u0008")", "\b"},
      {R"("\u0009")", "\t"},
      {R"("\u000a")", "\n"},
      {R"("\u000C")", "\f"},
      {R"("\u000d")", "\r"},
      {"\"\\u" "FEFF\"", "\xef\xbb\xbf"}, // byte-order mark escape
      {"\"\\u" "FFFE\"", "\xef\xbf\xbe"}, // noncharacters are still encoded
      {"\"\\u" "FDD0\"", "\xef\xb7\x90"},
      {"\"\\u" "FDEF\"", "\xef\xb7\xaf"},
      {R"("x\u0041y")", "xAy"},
      {R"("\u0041\u0042")", "AB"},
  };
  for (const auto& c : cases) {
    Json::String decoded;
    JSONTEST_ASSERT(Json::parseQuotedString(c.literal, decoded))
        << pqsShow(c.literal);
    JSONTEST_ASSERT(decoded == c.expected)
        << pqsShow(c.literal) << " -> " << pqsShow(decoded);
  }
}

JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r7_hex_digits_either_case) {
  const PqsDecodeCase cases[] = {
      {R"("\u00e9")", "\xc3\xa9"},     {R"("\u00E9")", "\xc3\xa9"},
      {R"("\u20ac")", "\xe2\x82\xac"}, {R"("\u20AC")", "\xe2\x82\xac"},
      {R"("\uabcd")", "\xea\xaf\x8d"}, {R"("\uABCD")", "\xea\xaf\x8d"},
      {R"("\uAbCd")", "\xea\xaf\x8d"},
  };
  for (const auto& c : cases) {
    Json::String decoded;
    JSONTEST_ASSERT(Json::parseQuotedString(c.literal, decoded))
        << pqsShow(c.literal);
    JSONTEST_ASSERT(decoded == c.expected)
        << pqsShow(c.literal) << " -> " << pqsShow(decoded);
  }
}

// R7: every code point outside the surrogate range, line separators included.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r7_every_bmp_code_point) {
  static const char hex[] = "0123456789ABCDEF";
  for (unsigned int cp = 0; cp <= 0xFFFF; ++cp) {
    if (cp >= 0xD800 && cp <= 0xDFFF)
      continue;
    Json::String literal = "\"\\u";
    for (int shift = 12; shift >= 0; shift -= 4)
      literal += hex[(cp >> shift) & 0xF];
    literal += '"';
    Json::String expected;
    if (cp < 0x80) {
      expected += static_cast<char>(cp);
    } else if (cp < 0x800) {
      expected += static_cast<char>(0xC0 | (cp >> 6));
      expected += static_cast<char>(0x80 | (cp & 0x3F));
    } else {
      expected += static_cast<char>(0xE0 | (cp >> 12));
      expected += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
      expected += static_cast<char>(0x80 | (cp & 0x3F));
    }
    Json::String decoded;
    const bool ok =
        Json::parseQuotedString(literal, decoded) && decoded == expected;
    JSONTEST_ASSERT(ok) << pqsShow(literal) << " -> " << pqsShow(decoded);
    if (!ok)
      break;
  }
}

JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest, test_r7_nul_escape) {
  Json::String decoded;
  JSONTEST_ASSERT(Json::parseQuotedString(R"("a\u0000b")", decoded));
  JSONTEST_ASSERT_EQUAL(3u, decoded.size());
  JSONTEST_ASSERT(decoded == Json::String("a\0b", 3)) << pqsShow(decoded);
}

// R8: \u needs exactly four hexadecimal digits, in both halves of a pair.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r8_rejects_malformed_unicode_escapes) {
  const Json::String cases[] = {
      R"("\u")",           R"("\u1")",          R"("\u12")",
      R"("\u123")",        R"("\u12G4")",       R"("\u0x41")",
      R"("\u+041")",       R"("\u-041")",       R"("\u 041")",
      R"("\uZZZZ")",       R"("\u004g")",       "\"\\u00\xc3\xa9\"",
      R"("\uD83D\uDE0")",  R"("\uD83D\uDEZZ")", R"("\uD83D\u")",
      R"("\uD83D\u+E00")", R"("\u{41}")",         R"("\u{1F600}")",
      "\"\\u\x10\x10\x14\x11\"", // control bytes that fold to "0041"
      "\"\\u\x19\x19\x19\x19\"",
  };
  for (const auto& literal : cases) {
    Json::String decoded;
    JSONTEST_ASSERT(!Json::parseQuotedString(literal, decoded))
        << pqsShow(literal);
  }
}

// R8: every non-hex byte in each of the four digit positions, in a single
// escape and in the second escape of a pair.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r8_rejects_every_non_hex_digit) {
  const Json::String hexDigits = "0123456789abcdefABCDEF";
  struct Template {
    Json::String prefix;
    Json::String digits;
  };
  const Template templates[] = {
      {"\"\\u", "0041"},
      {"\"\\uD83D\\u", "DE00"},
  };
  for (const auto& t : templates) {
    for (unsigned int b = 0x00; b <= 0xFF; ++b) {
      if (hexDigits.find(static_cast<char>(b)) != Json::String::npos)
        continue;
      for (size_t pos = 0; pos < 4; ++pos) {
        Json::String digits = t.digits;
        digits[pos] = static_cast<char>(b);
        const Json::String literal = t.prefix + digits + "\"";
        Json::String decoded;
        JSONTEST_ASSERT(!Json::parseQuotedString(literal, decoded))
            << pqsShow(literal);
      }
    }
  }
}

// R9: a high surrogate escape followed by a low one is one code point.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r9_surrogate_pairs) {
  const PqsDecodeCase cases[] = {
      {R"("\uD83D\uDE00")", "\xf0\x9f\x98\x80"},
      {R"("\ud83d\ude00")", "\xf0\x9f\x98\x80"},
      {R"("\uD800\uDC00")", "\xf0\x90\x80\x80"},
      {R"("\uDBFF\uDFFF")", "\xf4\x8f\xbf\xbf"},
      {R"("\ud834\udd1e")", "\xf0\x9d\x84\x9e"},
      {R"("a\uD83D\uDE00b")", "a\xf0\x9f\x98\x80"
                              "b"},
      {R"("\uD83D\uDE00\uD83D\uDE00")", "\xf0\x9f\x98\x80\xf0\x9f\x98\x80"},
  };
  for (const auto& c : cases) {
    Json::String decoded;
    JSONTEST_ASSERT(Json::parseQuotedString(c.literal, decoded))
        << pqsShow(c.literal);
    JSONTEST_ASSERT(decoded == c.expected)
        << pqsShow(c.literal) << " -> " << pqsShow(decoded);
  }
}

// R10: unpaired surrogates are rejected.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r10_rejects_unpaired_surrogates) {
  const Json::String cases[] = {
      R"("\uD800")",        R"("\uDBFF")",         R"("\uD83Dx")",
      R"("\uD83D\n")",      R"("\uD83D\u0041")",   R"("\uD83D\uD83D")",
      R"("\uD83D\uDBFF")",  R"("\uD83D\uE000")",   R"("\uDC00")",
      R"("\uDFFF")",        R"("a\uDE00b")",       R"("\uDE00\uD83D")",
      R"("\uD83D \uDE00")", R"("\uD83D\\uDE00")",  R"("\uD83D\UDE00")",
      "\"\\uD83D\\uDE00\\uDE00\"",  "\"\\uD83D\\uDE00\\uDC00\"",
      "\"\\uD83D\\uDE00x\\uDE00\"",
  };
  for (const auto& literal : cases) {
    Json::String decoded;
    JSONTEST_ASSERT(!Json::parseQuotedString(literal, decoded))
        << pqsShow(literal);
  }
}

// R11: decoded is replaced on success and untouched on failure.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r11_replaces_previous_content) {
  Json::String decoded = "previous";
  JSONTEST_ASSERT(Json::parseQuotedString(R"("new")", decoded));
  JSONTEST_ASSERT_STRING_EQUAL("new", decoded);

  decoded = "previous";
  JSONTEST_ASSERT(Json::parseQuotedString(R"("")", decoded));
  JSONTEST_ASSERT_STRING_EQUAL("", decoded);

  decoded = "previous";
  JSONTEST_ASSERT(Json::parseQuotedString(R"("a\nbA")", decoded));
  JSONTEST_ASSERT_STRING_EQUAL("a\nbA", decoded);
}

JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r11_unchanged_on_failure) {
  const Json::String cases[] = {
      R"("valid prefix\uD800")",
      R"("abc\q")",
      "\"abc",
      R"("abc\u12")",
      "\"ab\x01\"",
      "\"abc\"x",
      "\"valid\"rest\"",
      R"("abc\")",
      R"("a\nb\")",
      R"("abc\u12G4")",
      R"("abc\uDC00")",
      R"("abc\uD83Dx")",
      "\"abc\\uD83D\\u0041\"",
      R"("abc\uD83D\uDEZZ")",
      R"("abc\uD83D\uDE0")",
      "\"abc\\uD83D\\uDE00\\uDE00\"",
  };
  for (const auto& literal : cases) {
    Json::String decoded = "keep";
    JSONTEST_ASSERT(!Json::parseQuotedString(literal, decoded))
        << pqsShow(literal);
    JSONTEST_ASSERT(decoded == "keep")
        << pqsShow(literal) << " -> " << pqsShow(decoded);
  }
}

// R12: parseQuotedString undoes what the writer produces.
JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r12_inverse_of_valueToQuotedString) {
  const Json::String cases[] = {
      "",
      "plain text",
      "quote\" and back\\slash",
      "\b\f\n\r\t",
      "\x01\x1f",
      Json::String("a\0b", 3),
      Json::String("\0", 1),
      "\x7f",
      "caf\xc3\xa9",
      "\xe2\x82\xac"
      "100",
      "\xef\xbf\xbf",
      "\xf0\x9f\x98\x80",
      "\xf4\x8f\xbf\xbf",
      "mixed / \xc2\xa9 \xf0\x9d\x84\x9e \t end",
      "</script>",
  };
  Json::StreamWriterBuilder builder;
  for (const auto& s : cases) {
    const Json::String quoted = Json::valueToQuotedString(s.data(), s.size());
    Json::String decoded;
    JSONTEST_ASSERT(Json::parseQuotedString(quoted, decoded)) << pqsShow(quoted);
    JSONTEST_ASSERT(decoded == s)
        << pqsShow(s) << " -> " << pqsShow(quoted) << " -> "
        << pqsShow(decoded);

    const Json::String written = Json::writeString(builder, Json::Value(s));
    Json::String fromWriter;
    JSONTEST_ASSERT(Json::parseQuotedString(written, fromWriter))
        << pqsShow(written);
    JSONTEST_ASSERT(fromWriter == s)
        << pqsShow(s) << " -> " << pqsShow(written) << " -> "
        << pqsShow(fromWriter);
  }
}

JSONTEST_FIXTURE_LOCAL(ParseQuotedStringFeatureTest,
                       test_r12_inverse_of_emitUTF8_writer) {
  Json::String everyByte;
  for (unsigned int b = 0; b <= 0xFF; ++b)
    everyByte += static_cast<char>(b);
  const Json::String cases[] = {
      everyByte,
      "\xff",
      "\xc3",
      "\xed\xa0\x80",
      "\x80\x80",
      "\xc0\xaf",
      "\xf8\x88\x80\x80\x80",
      "caf\xc3\xa9",
      Json::String("\0"
                   "\x7f",
                   2),
  };
  Json::StreamWriterBuilder builder;
  builder["emitUTF8"] = true;
  for (const auto& s : cases) {
    const Json::String written = Json::writeString(builder, Json::Value(s));
    Json::String decoded;
    JSONTEST_ASSERT(Json::parseQuotedString(written, decoded))
        << pqsShow(written);
    JSONTEST_ASSERT(decoded == s)
        << pqsShow(s) << " -> " << pqsShow(written) << " -> "
        << pqsShow(decoded);
  }
}
