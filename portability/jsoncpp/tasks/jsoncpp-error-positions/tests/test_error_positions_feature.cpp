// Hidden tests: structured parse errors carry line, column and detail
// positions. Included at the end of main.cpp.

#if defined(__GNUC__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wdeprecated-declarations"
#endif

#include <type_traits>

struct ErrorPositionsTest : JsonTest::TestCase {
  struct Range {
    const char* doc;
    int lineStart;
    int columnStart;
    int lineLimit;
    int columnLimit;
  };

  struct Detail {
    const char* doc;
    ptrdiff_t offset;
    int line;
    int column;
  };

  static std::vector<Json::CharReader::StructuredError>
  charReaderErrors(const std::string& doc, Json::String* errs = nullptr,
                   bool strictRoot = false) {
    Json::CharReaderBuilder builder;
    if (strictRoot)
      builder["strictRoot"] = true;
    std::unique_ptr<Json::CharReader> reader(builder.newCharReader());
    Json::Value root;
    reader->parse(doc.data(), doc.data() + doc.size(), &root, errs);
    return reader->getStructuredErrors();
  }

  // true_type when T can be brace-initialized with eleven values, that is when
  // it has a data member after the ten that R1 lists.
  template <typename T>
  static auto initWithEleven(int)
      -> decltype(void(T{1, 2, "m", 3, 4, 5, 6, 7, 8, 9, {}}),
                  std::true_type());
  template <typename T> static std::false_type initWithEleven(...);

  static std::vector<Json::Reader::StructuredError>
  readerErrors(const std::string& doc, Json::String* formatted = nullptr,
               bool strict = false) {
    Json::Reader reader(strict ? Json::Features::strictMode()
                               : Json::Features::all());
    Json::Value root;
    reader.parse(doc, root);
    if (formatted)
      *formatted = reader.getFormattedErrorMessages();
    return reader.getStructuredErrors();
  }

  // Rebuilds the formatted message text from the structured fields alone.
  template <typename Error>
  static Json::String rebuild(const std::vector<Error>& errors) {
    Json::OStringStream os;
    for (const auto& e : errors) {
      os << "* Line " << e.line_start << ", Column " << e.column_start << "\n";
      os << "  " << e.message << "\n";
      if (e.offset_detail != -1)
        os << "See Line " << e.line_detail << ", Column " << e.column_detail
           << " for detail.\n";
    }
    return os.str();
  }

  // Both readers report exactly one error for doc; checks its start.
  void checkStart(const Range& c) {
    auto cr = charReaderErrors(c.doc);
    JSONTEST_ASSERT_EQUAL(1u, cr.size()) << "CharReader: " << c.doc;
    if (cr.size() == 1) {
      JSONTEST_ASSERT_EQUAL(c.lineStart, cr[0].line_start)
          << "CharReader: " << c.doc;
      JSONTEST_ASSERT_EQUAL(c.columnStart, cr[0].column_start)
          << "CharReader: " << c.doc;
    }
    auto r = readerErrors(c.doc);
    JSONTEST_ASSERT_EQUAL(1u, r.size()) << "Reader: " << c.doc;
    if (r.size() == 1) {
      JSONTEST_ASSERT_EQUAL(c.lineStart, r[0].line_start)
          << "Reader: " << c.doc;
      JSONTEST_ASSERT_EQUAL(c.columnStart, r[0].column_start)
          << "Reader: " << c.doc;
    }
  }

  // Both readers report exactly one error for doc; checks its limit.
  void checkLimit(const Range& c) {
    auto cr = charReaderErrors(c.doc);
    JSONTEST_ASSERT_EQUAL(1u, cr.size()) << "CharReader: " << c.doc;
    if (cr.size() == 1) {
      JSONTEST_ASSERT_EQUAL(c.lineLimit, cr[0].line_limit)
          << "CharReader: " << c.doc;
      JSONTEST_ASSERT_EQUAL(c.columnLimit, cr[0].column_limit)
          << "CharReader: " << c.doc;
    }
    auto r = readerErrors(c.doc);
    JSONTEST_ASSERT_EQUAL(1u, r.size()) << "Reader: " << c.doc;
    if (r.size() == 1) {
      JSONTEST_ASSERT_EQUAL(c.lineLimit, r[0].line_limit)
          << "Reader: " << c.doc;
      JSONTEST_ASSERT_EQUAL(c.columnLimit, r[0].column_limit)
          << "Reader: " << c.doc;
    }
  }

  // Both readers report exactly one error for doc; checks its detail fields.
  void checkDetail(const Detail& c) {
    auto cr = charReaderErrors(c.doc);
    JSONTEST_ASSERT_EQUAL(1u, cr.size()) << "CharReader: " << c.doc;
    if (cr.size() == 1) {
      JSONTEST_ASSERT_EQUAL(c.offset, cr[0].offset_detail)
          << "CharReader: " << c.doc;
      JSONTEST_ASSERT_EQUAL(c.line, cr[0].line_detail)
          << "CharReader: " << c.doc;
      JSONTEST_ASSERT_EQUAL(c.column, cr[0].column_detail)
          << "CharReader: " << c.doc;
    }
    auto r = readerErrors(c.doc);
    JSONTEST_ASSERT_EQUAL(1u, r.size()) << "Reader: " << c.doc;
    if (r.size() == 1) {
      JSONTEST_ASSERT_EQUAL(c.offset, r[0].offset_detail) << "Reader: " << c.doc;
      JSONTEST_ASSERT_EQUAL(c.line, r[0].line_detail) << "Reader: " << c.doc;
      JSONTEST_ASSERT_EQUAL(c.column, r[0].column_detail)
          << "Reader: " << c.doc;
    }
  }
};

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r1_char_reader_members) {
  using E = Json::CharReader::StructuredError;
  JSONTEST_ASSERT((std::is_same<decltype(E::line_start), int>::value));
  JSONTEST_ASSERT((std::is_same<decltype(E::column_start), int>::value));
  JSONTEST_ASSERT((std::is_same<decltype(E::line_limit), int>::value));
  JSONTEST_ASSERT((std::is_same<decltype(E::column_limit), int>::value));
  JSONTEST_ASSERT(
      (std::is_same<decltype(E::offset_detail), ptrdiff_t>::value));
  JSONTEST_ASSERT((std::is_same<decltype(E::line_detail), int>::value));
  JSONTEST_ASSERT((std::is_same<decltype(E::column_detail), int>::value));
  E e{1, 2, "m", 3, 4, 5, 6, 7, 8, 9};
  JSONTEST_ASSERT_EQUAL(1, e.offset_start);
  JSONTEST_ASSERT_EQUAL(2, e.offset_limit);
  JSONTEST_ASSERT_STRING_EQUAL("m", e.message);
  JSONTEST_ASSERT_EQUAL(3, e.line_start);
  JSONTEST_ASSERT_EQUAL(4, e.column_start);
  JSONTEST_ASSERT_EQUAL(5, e.line_limit);
  JSONTEST_ASSERT_EQUAL(6, e.column_limit);
  JSONTEST_ASSERT_EQUAL(7, e.offset_detail);
  JSONTEST_ASSERT_EQUAL(8, e.line_detail);
  JSONTEST_ASSERT_EQUAL(9, e.column_detail);
  // No data member beyond column_detail.
  JSONTEST_ASSERT(
      (std::is_same<decltype(initWithEleven<E>(0)), std::false_type>::value));
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r1_char_reader_large_positions) {
  // Full int members: a bad escape after 40000 line breaks and 40000 spaces
  // has lines and columns past 32767.
  const std::string doc =
      std::string(40000, '\n') + "[" + std::string(40000, ' ') + "\"\\q\"]";
  auto e = charReaderErrors(doc);
  JSONTEST_ASSERT_EQUAL(1u, e.size());
  if (e.size() == 1) {
    JSONTEST_ASSERT_EQUAL(40001, e[0].line_start);
    JSONTEST_ASSERT_EQUAL(40002, e[0].column_start);
    JSONTEST_ASSERT_EQUAL(40001, e[0].line_limit);
    JSONTEST_ASSERT_EQUAL(40006, e[0].column_limit);
    JSONTEST_ASSERT_EQUAL(80004, e[0].offset_detail);
    JSONTEST_ASSERT_EQUAL(40001, e[0].line_detail);
    JSONTEST_ASSERT_EQUAL(40005, e[0].column_detail);
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r2_reader_members) {
  using E = Json::Reader::StructuredError;
  JSONTEST_ASSERT((std::is_same<decltype(E::line_start), int>::value));
  JSONTEST_ASSERT((std::is_same<decltype(E::column_start), int>::value));
  JSONTEST_ASSERT((std::is_same<decltype(E::line_limit), int>::value));
  JSONTEST_ASSERT((std::is_same<decltype(E::column_limit), int>::value));
  JSONTEST_ASSERT(
      (std::is_same<decltype(E::offset_detail), ptrdiff_t>::value));
  JSONTEST_ASSERT((std::is_same<decltype(E::line_detail), int>::value));
  JSONTEST_ASSERT((std::is_same<decltype(E::column_detail), int>::value));
  E e{1, 2, "m", 3, 4, 5, 6, 7, 8, 9};
  JSONTEST_ASSERT_EQUAL(1, e.offset_start);
  JSONTEST_ASSERT_EQUAL(2, e.offset_limit);
  JSONTEST_ASSERT_STRING_EQUAL("m", e.message);
  JSONTEST_ASSERT_EQUAL(3, e.line_start);
  JSONTEST_ASSERT_EQUAL(4, e.column_start);
  JSONTEST_ASSERT_EQUAL(5, e.line_limit);
  JSONTEST_ASSERT_EQUAL(6, e.column_limit);
  JSONTEST_ASSERT_EQUAL(7, e.offset_detail);
  JSONTEST_ASSERT_EQUAL(8, e.line_detail);
  JSONTEST_ASSERT_EQUAL(9, e.column_detail);
  // No data member beyond column_detail, as in CharReader::StructuredError.
  JSONTEST_ASSERT(
      (std::is_same<decltype(initWithEleven<E>(0)), std::false_type>::value));
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r2_reader_large_positions) {
  // Full int members, as in CharReader::StructuredError.
  const std::string doc =
      std::string(40000, '\n') + "[" + std::string(40000, ' ') + "\"\\q\"]";
  auto e = readerErrors(doc);
  JSONTEST_ASSERT_EQUAL(1u, e.size());
  if (e.size() == 1) {
    JSONTEST_ASSERT_EQUAL(40001, e[0].line_start);
    JSONTEST_ASSERT_EQUAL(40002, e[0].column_start);
    JSONTEST_ASSERT_EQUAL(40001, e[0].line_limit);
    JSONTEST_ASSERT_EQUAL(40006, e[0].column_limit);
    JSONTEST_ASSERT_EQUAL(80004, e[0].offset_detail);
    JSONTEST_ASSERT_EQUAL(40001, e[0].line_detail);
    JSONTEST_ASSERT_EQUAL(40005, e[0].column_detail);
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r3_three_value_initializer_zeroes_new_members) {
  Json::CharReader::StructuredError c{4, 9, "msg"};
  JSONTEST_ASSERT_EQUAL(4, c.offset_start);
  JSONTEST_ASSERT_EQUAL(9, c.offset_limit);
  JSONTEST_ASSERT_STRING_EQUAL("msg", c.message);
  JSONTEST_ASSERT_EQUAL(0, c.line_start);
  JSONTEST_ASSERT_EQUAL(0, c.column_start);
  JSONTEST_ASSERT_EQUAL(0, c.line_limit);
  JSONTEST_ASSERT_EQUAL(0, c.column_limit);
  JSONTEST_ASSERT_EQUAL(0, c.offset_detail);
  JSONTEST_ASSERT_EQUAL(0, c.line_detail);
  JSONTEST_ASSERT_EQUAL(0, c.column_detail);

  Json::Reader::StructuredError r{4, 9, "msg"};
  JSONTEST_ASSERT_EQUAL(4, r.offset_start);
  JSONTEST_ASSERT_EQUAL(9, r.offset_limit);
  JSONTEST_ASSERT_STRING_EQUAL("msg", r.message);
  JSONTEST_ASSERT_EQUAL(0, r.line_start);
  JSONTEST_ASSERT_EQUAL(0, r.column_start);
  JSONTEST_ASSERT_EQUAL(0, r.line_limit);
  JSONTEST_ASSERT_EQUAL(0, r.column_limit);
  JSONTEST_ASSERT_EQUAL(0, r.offset_detail);
  JSONTEST_ASSERT_EQUAL(0, r.line_detail);
  JSONTEST_ASSERT_EQUAL(0, r.column_detail);
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r4_start_position) {
  const Range cases[] = {
      {"x", 1, 1, 0, 0},
      {"{\"a\" 1}", 1, 6, 0, 0},
      {"{\n  \"a\": 1,\n  \"b\" 2\n}", 3, 7, 0, 0},
      {"[1,\n2,\n\n x]", 4, 2, 0, 0},
  };
  for (const auto& c : cases)
    checkStart(c);
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r4_start_position_pointer_range_parse) {
  const std::string doc = "[1,\n2,\n\n x]";
  // A fresh Reader, and one that parsed a std::string of other lines before.
  for (int previous = 0; previous < 2; ++previous) {
    Json::Reader reader;
    Json::Value root;
    if (previous) {
      JSONTEST_ASSERT(reader.parse(std::string("{\n\n\n\n\n\n}"), root));
    }
    JSONTEST_ASSERT(!reader.parse(doc.data(), doc.data() + doc.size(), root));
    auto e = reader.getStructuredErrors();
    JSONTEST_ASSERT_EQUAL(1u, e.size()) << "previous parse: " << previous;
    if (e.size() == 1) {
      JSONTEST_ASSERT_EQUAL(4, e[0].line_start)
          << "previous parse: " << previous;
      JSONTEST_ASSERT_EQUAL(2, e[0].column_start)
          << "previous parse: " << previous;
    }
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r4_start_position_reused_reader) {
  // Positions come from the latest text, also after getStructuredErrors()
  // was called for an earlier one.
  const std::string first = "[1,\n x]";
  const std::string second = "[1, x]";
  Json::Value root;

  Json::CharReaderBuilder builder;
  std::unique_ptr<Json::CharReader> cr(builder.newCharReader());
  cr->parse(first.data(), first.data() + first.size(), &root, nullptr);
  auto c1 = cr->getStructuredErrors();
  JSONTEST_ASSERT_EQUAL(1u, c1.size());
  if (c1.size() == 1) {
    JSONTEST_ASSERT_EQUAL(2, c1[0].line_start);
    JSONTEST_ASSERT_EQUAL(2, c1[0].column_start);
  }
  cr->parse(second.data(), second.data() + second.size(), &root, nullptr);
  auto c2 = cr->getStructuredErrors();
  JSONTEST_ASSERT_EQUAL(1u, c2.size());
  if (c2.size() == 1) {
    JSONTEST_ASSERT_EQUAL(1, c2[0].line_start);
    JSONTEST_ASSERT_EQUAL(5, c2[0].column_start);
  }

  Json::Reader r;
  r.parse(first, root);
  auto r1 = r.getStructuredErrors();
  JSONTEST_ASSERT_EQUAL(1u, r1.size());
  if (r1.size() == 1) {
    JSONTEST_ASSERT_EQUAL(2, r1[0].line_start);
    JSONTEST_ASSERT_EQUAL(2, r1[0].column_start);
  }
  r.parse(second, root);
  auto r2 = r.getStructuredErrors();
  JSONTEST_ASSERT_EQUAL(1u, r2.size());
  if (r2.size() == 1) {
    JSONTEST_ASSERT_EQUAL(1, r2[0].line_start);
    JSONTEST_ASSERT_EQUAL(5, r2[0].column_start);
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r4_nul_byte_in_text) {
  // A NUL byte (here in a comment) does not end the text: the LF after it
  // still counts.
  const std::string doc("[1,/*\0*/\n x]", 12);
  auto cr = charReaderErrors(doc);
  JSONTEST_ASSERT_EQUAL(1u, cr.size());
  if (cr.size() == 1) {
    JSONTEST_ASSERT_EQUAL(2, cr[0].line_start);
    JSONTEST_ASSERT_EQUAL(2, cr[0].column_start);
  }
  auto r = readerErrors(doc);
  JSONTEST_ASSERT_EQUAL(1u, r.size());
  if (r.size() == 1) {
    JSONTEST_ASSERT_EQUAL(2, r[0].line_start);
    JSONTEST_ASSERT_EQUAL(2, r[0].column_start);
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r4_reader_keeps_bom_in_text) {
  // The legacy Reader does not skip a byte order mark: it is part of the
  // text, so the error at offset 0 is at line 1, column 1.
  auto r = readerErrors("\xEF\xBB\xBF[1 2]");
  JSONTEST_ASSERT_EQUAL(1u, r.size());
  if (r.size() == 1) {
    JSONTEST_ASSERT_EQUAL(0, r[0].offset_start);
    JSONTEST_ASSERT_EQUAL(1, r[0].line_start);
    JSONTEST_ASSERT_EQUAL(1, r[0].column_start);
    JSONTEST_ASSERT_EQUAL(1, r[0].line_limit);
    JSONTEST_ASSERT_EQUAL(2, r[0].column_limit);
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r5_limit_position) {
  const Range cases[] = {
      {"x", 0, 0, 1, 2},
      {"{\"a\" 1}", 0, 0, 1, 7},
      {"{\"key\" : \"bad\\q\"}", 0, 0, 1, 17},
      {"[1,\n2,\n\n x]", 0, 0, 4, 3},
      // Error at the end of the document: just past the last byte.
      {"[1, 2", 0, 0, 1, 6},
      {"[1, 2\n", 0, 0, 2, 1},
      // A range that spans a line break.
      {"[\"abc\ndef", 0, 0, 2, 4},
      // Ranges ending in a lone CR and in a CR LF pair.
      {"[\"ab\r", 0, 0, 2, 1},
      {"[\"ab\r\n", 0, 0, 2, 1},
  };
  for (const auto& c : cases)
    checkLimit(c);
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r5_limit_position_whole_document_range) {
  const std::string doc = "\n  42\n";
  auto cr = charReaderErrors(doc, nullptr, true);
  JSONTEST_ASSERT_EQUAL(1u, cr.size());
  if (cr.size() == 1) {
    JSONTEST_ASSERT_EQUAL(1, cr[0].line_start);
    JSONTEST_ASSERT_EQUAL(1, cr[0].column_start);
    JSONTEST_ASSERT_EQUAL(3, cr[0].line_limit);
    JSONTEST_ASSERT_EQUAL(1, cr[0].column_limit);
  }
  auto r = readerErrors(doc, nullptr, true);
  JSONTEST_ASSERT_EQUAL(1u, r.size());
  if (r.size() == 1) {
    JSONTEST_ASSERT_EQUAL(1, r[0].line_start);
    JSONTEST_ASSERT_EQUAL(1, r[0].column_start);
    JSONTEST_ASSERT_EQUAL(3, r[0].line_limit);
    JSONTEST_ASSERT_EQUAL(1, r[0].column_limit);
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r5_limit_after_one_byte_line_break) {
  // The strict-root error on a text that is one line break covers [0, 1):
  // its limit is just after the break, line 2, column 1.
  const char* docs[] = {"\n", "\r"};
  for (const char* doc : docs) {
    auto cr = charReaderErrors(doc, nullptr, true);
    JSONTEST_ASSERT(!cr.empty());
    if (!cr.empty()) {
      JSONTEST_ASSERT_EQUAL(0, cr.back().offset_start);
      JSONTEST_ASSERT_EQUAL(1, cr.back().offset_limit);
      JSONTEST_ASSERT_EQUAL(1, cr.back().line_start);
      JSONTEST_ASSERT_EQUAL(1, cr.back().column_start);
      JSONTEST_ASSERT_EQUAL(2, cr.back().line_limit);
      JSONTEST_ASSERT_EQUAL(1, cr.back().column_limit);
    }
    auto r = readerErrors(doc, nullptr, true);
    JSONTEST_ASSERT(!r.empty());
    if (!r.empty()) {
      JSONTEST_ASSERT_EQUAL(0, r.back().offset_start);
      JSONTEST_ASSERT_EQUAL(1, r.back().offset_limit);
      JSONTEST_ASSERT_EQUAL(1, r.back().line_start);
      JSONTEST_ASSERT_EQUAL(1, r.back().column_start);
      JSONTEST_ASSERT_EQUAL(2, r.back().line_limit);
      JSONTEST_ASSERT_EQUAL(1, r.back().column_limit);
    }
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r6_line_breaks) {
  const Range cases[] = {
      {"[1,\r\n2,\r\n x]", 3, 2, 3, 3}, // CR LF counts once
      {"[1,\r2,\r x]", 3, 2, 3, 3},     // lone CR
      {"[1,\n\r\n\r x]", 4, 2, 4, 3},   // LF, CR LF, CR
      {"[1,\n\r x]", 3, 2, 3, 3},       // LF then CR is two breaks
      {"[\"ab\r\ncd", 1, 2, 2, 3},      // range crossing CR LF
      {"[\"ab\rcd", 1, 2, 2, 3},        // range crossing a lone CR
      // U+2028 and U+2029 are not line breaks.
      {"[\"\xE2\x80\xA8\xE2\x80\xA9\", x]", 1, 12, 1, 13},
      // Nor are U+0085, form feed and vertical tab.
      {"[\"\xC2\x85\", x]", 1, 8, 1, 9},
      {"[1,/*\f\v*/ x]", 1, 11, 1, 12},
      {"[\"a\fz\"]", 1, 2, 1, 7},
  };
  for (const auto& c : cases) {
    checkStart(c);
    checkLimit(c);
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r6_crlf_between_start_and_detail) {
  // A CR LF pair between an error's start and its detail is one break.
  Json::Reader reader;
  Json::Value root;
  JSONTEST_ASSERT(reader.parse("{\"a\": 1,\r\n \"b\": 2}", root));
  JSONTEST_ASSERT(reader.pushError(root["a"], "a and b", root["b"]));
  auto e = reader.getStructuredErrors();
  JSONTEST_ASSERT_EQUAL(1u, e.size());
  if (e.size() == 1) {
    JSONTEST_ASSERT_EQUAL(1, e[0].line_start);
    JSONTEST_ASSERT_EQUAL(7, e[0].column_start);
    JSONTEST_ASSERT_EQUAL(16, e[0].offset_detail);
    JSONTEST_ASSERT_EQUAL(2, e[0].line_detail);
    JSONTEST_ASSERT_EQUAL(7, e[0].column_detail);
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r7_columns_count_bytes) {
  const Range cases[] = {
      // U+00E9 (2 bytes) and U+4F50 (3 bytes) before the error.
      {"[\"\xC3\xA9\xE4\xBD\x90\", x]", 1, 11, 1, 12},
      // Each tab is one column.
      {"[1,\t\tx]", 1, 6, 1, 7},
      // U+1F600 (4 bytes) on the second line.
      {"[\n\"\xF0\x9F\x98\x80\" x]", 2, 8, 2, 9},
      // Any other control byte is one column too.
      {"[\"a\x01z\"]", 1, 2, 1, 7},
      {"[1,/*\x01*/ x]", 1, 10, 1, 11},
  };
  for (const auto& c : cases) {
    checkStart(c);
    checkLimit(c);
  }
  // The detail column counts bytes too: U+00E9 before a bad escape.
  const Detail detail = {"[\"\xC3\xA9\\q\"]", 6, 1, 7};
  checkDetail(detail);
  // A tab before the detail is one column, not a tab stop.
  const Detail tab = {"[\t\"\\q\"]", 5, 1, 6};
  checkDetail(tab);
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r8_detail_location) {
  const Detail cases[] = {
      {"{\"key\" : \"bad\\q\"}", 15, 1, 16},
      {"[ \"\\ud801\" ]", 9, 1, 10},
      {"[\"a\tb\"]", 3, 1, 4},
      {"[\n  \"ok\",\n  \"x\\u12G4\"\n]", 19, 3, 10},
      {"[\r\n\"\\x\"]", 6, 2, 4},
      // A raw line break inside the string, before the detail location.
      {"[\"\\u1\n23\"]", 6, 2, 1},
      {"[\"\\u1\r23\"]", 6, 2, 1},
      {"[\"\\ud801\nxxxxxx\"]", 9, 2, 1},
      // The detail location is itself a line break (a control character).
      {"[\"a\nb\"]", 3, 1, 4},
      {"[\"a\rb\"]", 3, 1, 4},
      {"[\"a\r\nb\"]", 3, 1, 4},
  };
  for (const auto& c : cases)
    checkDetail(c);
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r9_no_detail_location) {
  const Detail cases[] = {
      {"x", -1, 0, 0},
      {"{\"a\" 1}", -1, 0, 0},
      {"[1, 2", -1, 0, 0},
      {"[\"abc\ndef", -1, 0, 0},
      {"[1,\n2,\n\n x]", -1, 0, 0},
  };
  for (const auto& c : cases)
    checkDetail(c);
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r9_no_detail_after_error_with_detail) {
  // pushError with a detail location, then without.
  {
    Json::Reader reader;
    Json::Value root;
    JSONTEST_ASSERT(reader.parse("{\"a\": 1,\n \"b\": 2}", root));
    JSONTEST_ASSERT(reader.pushError(root["a"], "with detail", root["b"]));
    JSONTEST_ASSERT(reader.pushError(root["b"], "without detail"));
    auto errors = reader.getStructuredErrors();
    JSONTEST_ASSERT_EQUAL(2u, errors.size());
    if (errors.size() == 2) {
      JSONTEST_ASSERT_EQUAL(15, errors[0].offset_detail);
      JSONTEST_ASSERT_EQUAL(-1, errors[1].offset_detail);
      JSONTEST_ASSERT_EQUAL(0, errors[1].line_detail);
      JSONTEST_ASSERT_EQUAL(0, errors[1].column_detail);
    }
  }
  // A bad escape (detail at offset 3), then the strict-root error (none).
  const std::string doc = "\"\\q\"";
  auto cr = charReaderErrors(doc, nullptr, true);
  JSONTEST_ASSERT_EQUAL(2u, cr.size());
  if (cr.size() == 2) {
    JSONTEST_ASSERT_EQUAL(3, cr[0].offset_detail);
    JSONTEST_ASSERT_EQUAL(-1, cr[1].offset_detail);
    JSONTEST_ASSERT_EQUAL(0, cr[1].line_detail);
    JSONTEST_ASSERT_EQUAL(0, cr[1].column_detail);
  }
  auto r = readerErrors(doc, nullptr, true);
  JSONTEST_ASSERT_EQUAL(2u, r.size());
  if (r.size() == 2) {
    JSONTEST_ASSERT_EQUAL(3, r[0].offset_detail);
    JSONTEST_ASSERT_EQUAL(-1, r[1].offset_detail);
    JSONTEST_ASSERT_EQUAL(0, r[1].line_detail);
    JSONTEST_ASSERT_EQUAL(0, r[1].column_detail);
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r10_agrees_with_formatted_messages) {
  const char* docs[] = {
      "x",
      "{\"a\" 1}",
      "{\n  \"a\": 1,\n  \"b\" 2\n}",
      "[1, 2\n",
      "[\"abc\ndef",
      "[1,\r\n2,\r\n x]",
      "[1,\r2,\r x]",
      "[\"\xC3\xA9\xE4\xBD\x90\", x]",
      "{\"key\" : \"bad\\q\"}",
      "[\n  \"ok\",\n  \"x\\u12G4\"\n]",
      "[\r\n\"\\x\"]",
      "[\"a\tb\"]",
  };
  for (const char* doc : docs) {
    Json::String errs;
    auto cr = charReaderErrors(doc, &errs);
    JSONTEST_ASSERT(!cr.empty()) << "CharReader: " << doc;
    JSONTEST_ASSERT_STRING_EQUAL(errs, rebuild(cr)) << "CharReader: " << doc;

    Json::String formatted;
    auto r = readerErrors(doc, &formatted);
    JSONTEST_ASSERT(!r.empty()) << "Reader: " << doc;
    JSONTEST_ASSERT_STRING_EQUAL(formatted, rebuild(r)) << "Reader: " << doc;
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r10_agrees_with_formatted_messages_two_errors) {
  // A syntax error followed by the strict-root error: two entries.
  const std::string doc = "\n  tru\n";
  Json::String errs;
  auto cr = charReaderErrors(doc, &errs, true);
  JSONTEST_ASSERT_EQUAL(2u, cr.size());
  JSONTEST_ASSERT_STRING_EQUAL(errs, rebuild(cr));

  Json::String formatted;
  auto r = readerErrors(doc, &formatted, true);
  JSONTEST_ASSERT_EQUAL(2u, r.size());
  JSONTEST_ASSERT_STRING_EQUAL(formatted, rebuild(r));
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r10_agrees_with_formatted_messages_detail_at_start) {
  // A detail location at offset 0, the start of the text, is reported too.
  Json::Reader reader;
  Json::Value root;
  JSONTEST_ASSERT(reader.parse("{\"a\": 1,\n \"b\": 2}", root));
  JSONTEST_ASSERT(reader.pushError(root["b"], "b and root", root));
  const Json::String formatted = reader.getFormattedErrorMessages();
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 2, Column 7\n  b and root\nSee Line 1, Column 1 for detail.\n",
      formatted);
  JSONTEST_ASSERT_STRING_EQUAL(formatted, rebuild(reader.getStructuredErrors()));
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r10_formatted_messages_unchanged_at_lf_of_crlf) {
  // The detail location is the LF of a CR LF pair: the formatted messages
  // print it as column 0 of the next line, and the structured errors agree.
  const std::string doc = "[\"\\u1\r\n23\"]";
  const Json::String expected =
      "* Line 1, Column 2\n"
      "  Bad unicode escape sequence in string: hexadecimal digit expected.\n"
      "See Line 2, Column 0 for detail.\n";
  Json::String errs;
  auto cr = charReaderErrors(doc, &errs);
  JSONTEST_ASSERT_STRING_EQUAL(expected, errs);
  JSONTEST_ASSERT_STRING_EQUAL(expected, rebuild(cr));

  Json::String formatted;
  auto r = readerErrors(doc, &formatted);
  JSONTEST_ASSERT_STRING_EQUAL(expected, formatted);
  JSONTEST_ASSERT_STRING_EQUAL(expected, rebuild(r));
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r11_counted_after_bom) {
  {
    auto e = charReaderErrors("\xEF\xBB\xBF[1 2]");
    JSONTEST_ASSERT_EQUAL(1u, e.size());
    if (e.size() == 1) {
      JSONTEST_ASSERT_EQUAL(1, e[0].line_start);
      JSONTEST_ASSERT_EQUAL(4, e[0].column_start);
      JSONTEST_ASSERT_EQUAL(1, e[0].line_limit);
      JSONTEST_ASSERT_EQUAL(5, e[0].column_limit);
    }
  }
  {
    auto e = charReaderErrors("\xEF\xBB\xBF[\"\\q\"]");
    JSONTEST_ASSERT_EQUAL(1u, e.size());
    if (e.size() == 1) {
      JSONTEST_ASSERT_EQUAL(1, e[0].line_start);
      JSONTEST_ASSERT_EQUAL(2, e[0].column_start);
      JSONTEST_ASSERT_EQUAL(1, e[0].line_limit);
      JSONTEST_ASSERT_EQUAL(6, e[0].column_limit);
      JSONTEST_ASSERT_EQUAL(4, e[0].offset_detail);
      JSONTEST_ASSERT_EQUAL(1, e[0].line_detail);
      JSONTEST_ASSERT_EQUAL(5, e[0].column_detail);
    }
  }
  {
    auto e = charReaderErrors("\xEF\xBB\xBF[1,\n x]");
    JSONTEST_ASSERT_EQUAL(1u, e.size());
    if (e.size() == 1) {
      JSONTEST_ASSERT_EQUAL(2, e[0].line_start);
      JSONTEST_ASSERT_EQUAL(2, e[0].column_start);
    }
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r11_kept_bom_is_part_of_text) {
  // With skipBom false the mark is not skipped: its first byte is 1, 1.
  Json::CharReaderBuilder builder;
  builder["skipBom"] = false;
  std::unique_ptr<Json::CharReader> reader(builder.newCharReader());
  const std::string doc = "\xEF\xBB\xBF[1 2]";
  Json::Value root;
  reader->parse(doc.data(), doc.data() + doc.size(), &root, nullptr);
  auto e = reader->getStructuredErrors();
  JSONTEST_ASSERT_EQUAL(1u, e.size());
  if (e.size() == 1) {
    JSONTEST_ASSERT_EQUAL(0, e[0].offset_start);
    JSONTEST_ASSERT_EQUAL(1, e[0].line_start);
    JSONTEST_ASSERT_EQUAL(1, e[0].column_start);
    JSONTEST_ASSERT_EQUAL(1, e[0].line_limit);
    JSONTEST_ASSERT_EQUAL(2, e[0].column_limit);
  }
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest, test_r12_push_error_positions) {
  Json::Reader reader;
  Json::Value root;
  JSONTEST_ASSERT(reader.parse("{\n  \"AUTHOR\" : 123\n}", root));
  JSONTEST_ASSERT(reader.pushError(root["AUTHOR"], "AUTHOR must be a string"));
  JSONTEST_ASSERT(reader.pushError(root, "root problem", root["AUTHOR"]));
  auto errors = reader.getStructuredErrors();
  JSONTEST_ASSERT_EQUAL(2u, errors.size());
  if (errors.size() != 2)
    return;

  JSONTEST_ASSERT_EQUAL(2, errors[0].line_start);
  JSONTEST_ASSERT_EQUAL(14, errors[0].column_start);
  JSONTEST_ASSERT_EQUAL(2, errors[0].line_limit);
  JSONTEST_ASSERT_EQUAL(17, errors[0].column_limit);
  JSONTEST_ASSERT_EQUAL(-1, errors[0].offset_detail);
  JSONTEST_ASSERT_EQUAL(0, errors[0].line_detail);
  JSONTEST_ASSERT_EQUAL(0, errors[0].column_detail);

  JSONTEST_ASSERT_EQUAL(1, errors[1].line_start);
  JSONTEST_ASSERT_EQUAL(1, errors[1].column_start);
  JSONTEST_ASSERT_EQUAL(3, errors[1].line_limit);
  JSONTEST_ASSERT_EQUAL(2, errors[1].column_limit);
  JSONTEST_ASSERT_EQUAL(15, errors[1].offset_detail);
  JSONTEST_ASSERT_EQUAL(2, errors[1].line_detail);
  JSONTEST_ASSERT_EQUAL(14, errors[1].column_detail);
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r12_push_error_detail_anywhere_in_text) {
  Json::Reader reader;
  Json::Value root;
  JSONTEST_ASSERT(reader.parse("{\"a\": 1,\n \"b\": 2}", root));
  // Detail after the value, outside its range.
  JSONTEST_ASSERT(reader.pushError(root["a"], "a and b", root["b"]));
  // Detail at offset 0, the start of the text.
  JSONTEST_ASSERT(reader.pushError(root["b"], "b and root", root));
  auto errors = reader.getStructuredErrors();
  JSONTEST_ASSERT_EQUAL(2u, errors.size());
  if (errors.size() != 2)
    return;

  JSONTEST_ASSERT_EQUAL(1, errors[0].line_start);
  JSONTEST_ASSERT_EQUAL(7, errors[0].column_start);
  JSONTEST_ASSERT_EQUAL(15, errors[0].offset_detail);
  JSONTEST_ASSERT_EQUAL(2, errors[0].line_detail);
  JSONTEST_ASSERT_EQUAL(7, errors[0].column_detail);

  JSONTEST_ASSERT_EQUAL(2, errors[1].line_start);
  JSONTEST_ASSERT_EQUAL(7, errors[1].column_start);
  JSONTEST_ASSERT_EQUAL(0, errors[1].offset_detail);
  JSONTEST_ASSERT_EQUAL(1, errors[1].line_detail);
  JSONTEST_ASSERT_EQUAL(1, errors[1].column_detail);
}

JSONTEST_FIXTURE_LOCAL(ErrorPositionsTest,
                       test_r12_push_error_detail_at_value_start) {
  Json::Reader reader;
  Json::Value root;
  JSONTEST_ASSERT(reader.parse("{\"a\": 1,\n \"b\": 2}", root));
  // The detail location is where the value itself starts.
  JSONTEST_ASSERT(reader.pushError(root["b"], "b itself", root["b"]));
  auto errors = reader.getStructuredErrors();
  JSONTEST_ASSERT_EQUAL(1u, errors.size());
  if (errors.size() != 1)
    return;

  JSONTEST_ASSERT_EQUAL(2, errors[0].line_start);
  JSONTEST_ASSERT_EQUAL(7, errors[0].column_start);
  JSONTEST_ASSERT_EQUAL(15, errors[0].offset_detail);
  JSONTEST_ASSERT_EQUAL(2, errors[0].line_detail);
  JSONTEST_ASSERT_EQUAL(7, errors[0].column_detail);
}

#if defined(__GNUC__)
#pragma GCC diagnostic pop
#endif
