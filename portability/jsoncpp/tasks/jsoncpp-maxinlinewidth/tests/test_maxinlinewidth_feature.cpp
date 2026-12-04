// Tests for the StreamWriterBuilder "maxInlineWidth" setting.

struct MaxInlineWidthTest : JsonTest::TestCase {};

static Json::Value miwParse(const char* text) {
  Json::CharReaderBuilder rb;
  std::unique_ptr<Json::CharReader> reader(rb.newCharReader());
  Json::Value root;
  Json::String errs;
  if (!reader->parse(text, text + std::strlen(text), &root, &errs))
    return Json::Value("parse error");
  return root;
}

static Json::String miwWrite(const Json::Value& root, const Json::Value& width,
                             const char* commentStyle = "All") {
  Json::StreamWriterBuilder b;
  b["commentStyle"] = commentStyle;
  b["maxInlineWidth"] = width;
  return Json::writeString(b, root);
}

static Json::Value miwRange(int n) {
  Json::Value v(Json::arrayValue);
  for (int i = 0; i < n; ++i)
    v.append(i);
  return v;
}

static std::string miwRangeOneLine(int n) {
  std::string s = "[ ";
  for (int i = 0; i < n; ++i)
    s += (i ? ", " : "") + std::to_string(i);
  return s + " ]";
}

static std::string miwRangeMultiline(int n) {
  std::string s = "[";
  for (int i = 0; i < n; ++i)
    s += "\n\t" + std::to_string(i) + (i + 1 < n ? "," : "");
  return s + "\n]";
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest, test_r1_default_is_integer_zero) {
  Json::StreamWriterBuilder b;
  JSONTEST_ASSERT(b.settings_.isMember("maxInlineWidth"));
  JSONTEST_ASSERT(b.settings_["maxInlineWidth"].type() == Json::intValue);
  JSONTEST_ASSERT_EQUAL(0, b.settings_["maxInlineWidth"].asInt());

  Json::Value settings;
  Json::StreamWriterBuilder::setDefaults(&settings);
  JSONTEST_ASSERT(settings.isMember("maxInlineWidth"));
  JSONTEST_ASSERT(settings["maxInlineWidth"].type() == Json::intValue);
  JSONTEST_ASSERT_EQUAL(0, settings["maxInlineWidth"].asInt());
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest, test_r2_zero_null_or_absent_keep_layout) {
  const Json::Value small = miwParse("{\"a\":[1,2,3]}");
  const Json::Value wide = miwRange(30);
  Json::Value commented = miwParse("[1,2]");
  commented[0].setComment("// one", Json::commentAfterOnSameLine);
  // One-line forms of 73 and 74 characters.
  const std::string x67(67, 'x'), x68(68, 'x');
  Json::Value str73(Json::arrayValue), str74(Json::arrayValue);
  str73.append(x67);
  str74.append(x68);
  // 24 and 25 nulls, written as nothing with dropNullPlaceholders.
  Json::Value nulls24(Json::arrayValue);
  std::string nullsOneLine24 = "[ ", nullsMultiline24 = "[";
  for (int i = 0; i < 24; ++i)
    nulls24.append(Json::Value());
  for (int i = 0; i < 23; ++i) {
    nullsOneLine24 += ", ";
    nullsMultiline24 += "\n\t,";
  }
  nullsOneLine24 += " ]";
  const std::string nullsMultiline25 = nullsMultiline24 + "\n\t,\n\t\n]";
  nullsMultiline24 += "\n\t\n]";
  Json::Value nulls25 = nulls24;
  nulls25.append(Json::Value());
  // Empty containers do not prevent the legacy "None" one-line form.
  const Json::Value empties = miwParse("[[],{},1]");

  // Control: a positive width is in effect for this document.
  JSONTEST_ASSERT_STRING_EQUAL("{\n\t\"a\" : [ 1, 2, 3 ]\n}",
                               miwWrite(small, Json::Value(100)));

  for (int mode = 0; mode < 3; ++mode) {
    for (const char* cs : {"All", "None"}) {
      Json::StreamWriterBuilder b;
      b["commentStyle"] = cs;
      if (mode == 0)
        b["maxInlineWidth"] = 0;
      else if (mode == 1)
        b["maxInlineWidth"] = Json::Value();
      else
        b.settings_.removeMember("maxInlineWidth");
      const bool all = std::string(cs) == "All";
      JSONTEST_ASSERT_STRING_EQUAL(
          all ? "{\n\t\"a\" : \n\t[\n\t\t1,\n\t\t2,\n\t\t3\n\t]\n}"
              : "{\n\t\"a\" : [ 1, 2, 3 ]\n}",
          Json::writeString(b, small))
          << "mode=" << mode << " commentStyle=" << cs;
      JSONTEST_ASSERT_STRING_EQUAL(miwRangeMultiline(30),
                                   Json::writeString(b, wide))
          << "mode=" << mode << " commentStyle=" << cs;
      JSONTEST_ASSERT_STRING_EQUAL(all ? "[\n\t1, // one\n\t2\n]"
                                       : "[\n\t1,\n\t2\n]",
                                   Json::writeString(b, commented))
          << "mode=" << mode << " commentStyle=" << cs;
      JSONTEST_ASSERT_STRING_EQUAL(all ? "[\n\t\"" + x67 + "\"\n]"
                                       : "[ \"" + x67 + "\" ]",
                                   Json::writeString(b, str73))
          << "mode=" << mode << " commentStyle=" << cs;
      JSONTEST_ASSERT_STRING_EQUAL("[\n\t\"" + x68 + "\"\n]",
                                   Json::writeString(b, str74))
          << "mode=" << mode << " commentStyle=" << cs;
      JSONTEST_ASSERT_STRING_EQUAL(all ? "[\n\t[],\n\t{},\n\t1\n]"
                                       : "[ [], {}, 1 ]",
                                   Json::writeString(b, empties))
          << "mode=" << mode << " commentStyle=" << cs;
      b["dropNullPlaceholders"] = true;
      JSONTEST_ASSERT_STRING_EQUAL(all ? nullsMultiline24 : nullsOneLine24,
                                   Json::writeString(b, nulls24))
          << "mode=" << mode << " commentStyle=" << cs;
      JSONTEST_ASSERT_STRING_EQUAL(nullsMultiline25,
                                   Json::writeString(b, nulls25))
          << "mode=" << mode << " commentStyle=" << cs;
    }
  }
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest, test_r3_inline_when_it_fits) {
  const Json::Value nums = miwParse("[1,2,3]");
  for (const char* cs : {"All", "None"}) {
    for (int width : {11, 12, 1000}) {
      JSONTEST_ASSERT_STRING_EQUAL("[ 1, 2, 3 ]",
                                   miwWrite(nums, Json::Value(width), cs))
          << "commentStyle=" << cs << " width=" << width;
    }
    // Widths beyond 32 bits are used at their full value.
    for (Json::UInt64 width :
         {Json::UInt64(1) << 40, (Json::UInt64(1) << 32) + 10,
          Json::UInt64(1) << 63, ~Json::UInt64(0)}) {
      JSONTEST_ASSERT_STRING_EQUAL("[ 1, 2, 3 ]",
                                   miwWrite(nums, Json::Value(width), cs))
          << "commentStyle=" << cs << " width=" << width;
    }
    JSONTEST_ASSERT_STRING_EQUAL(
        "[ 1, 2, 3 ]", miwWrite(nums, Json::Value(Json::Int64(1) << 40), cs))
        << "commentStyle=" << cs;
    JSONTEST_ASSERT_STRING_EQUAL(
        "[ \"x\", 2, false, null, 1.5 ]",
        miwWrite(miwParse("[\"x\",2,false,null,1.5]"), Json::Value(100), cs))
        << "commentStyle=" << cs;
    // Json::uintValue elements are scalars too.
    Json::Value uints(Json::arrayValue);
    uints.append(Json::Value(1u));
    uints.append(Json::Value(2u));
    JSONTEST_ASSERT(uints[0].type() == Json::uintValue);
    JSONTEST_ASSERT_STRING_EQUAL("[ 1, 2 ]",
                                 miwWrite(uints, Json::Value(100), cs))
        << "commentStyle=" << cs;
  }
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest, test_r3_replaces_builtin_limit) {
  // 30 elements, 112 characters on one line.
  const Json::Value wide = miwRange(30);
  JSONTEST_ASSERT_EQUAL(112u, miwRangeOneLine(30).size());
  for (const char* cs : {"All", "None"}) {
    JSONTEST_ASSERT_STRING_EQUAL(miwRangeOneLine(30),
                                 miwWrite(wide, Json::Value(112), cs))
        << "commentStyle=" << cs;
    JSONTEST_ASSERT_STRING_EQUAL(miwRangeOneLine(30),
                                 miwWrite(wide, Json::Value(200), cs))
        << "commentStyle=" << cs;
  }

  // The 25-element limit is gone for N below 74 too: 25 nulls written as
  // nothing (dropNullPlaceholders) take 52 characters on one line.
  Json::Value nulls(Json::arrayValue);
  std::string nullsOneLine = "[ ";
  for (int i = 0; i < 25; ++i)
    nulls.append(Json::Value());
  for (int i = 0; i < 24; ++i)
    nullsOneLine += ", ";
  nullsOneLine += " ]";
  JSONTEST_ASSERT_EQUAL(52u, nullsOneLine.size());
  for (const char* cs : {"All", "None"}) {
    for (int width : {52, 60, 73}) {
      Json::StreamWriterBuilder b;
      b["commentStyle"] = cs;
      b["dropNullPlaceholders"] = true;
      b["maxInlineWidth"] = width;
      JSONTEST_ASSERT_STRING_EQUAL(nullsOneLine, Json::writeString(b, nulls))
          << "commentStyle=" << cs << " width=" << width;
    }
  }
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest, test_r4_too_wide_is_one_per_line) {
  struct Case {
    const char* json;
    int width;
    const char* expected;
  };
  const Case cases[] = {
      {"[1,2,3]", 10, "[\n\t1,\n\t2,\n\t3\n]"},
      {"[1,2,3]", 1, "[\n\t1,\n\t2,\n\t3\n]"},
      {"{\"a\":[1,2,3,4]}", 13,
       "{\n\t\"a\" : \n\t[\n\t\t1,\n\t\t2,\n\t\t3,\n\t\t4\n\t]\n}"},
      {"[\"abc\",\"def\"]", 15, "[\n\t\"abc\",\n\t\"def\"\n]"},
  };
  const Json::StreamWriterBuilder defaults;
  for (const Case& c : cases) {
    const Json::Value root = miwParse(c.json);
    const Json::String legacy = Json::writeString(defaults, root);
    JSONTEST_ASSERT_STRING_EQUAL(c.expected, legacy) << c.json;
    for (const char* cs : {"All", "None"}) {
      JSONTEST_ASSERT_STRING_EQUAL(legacy,
                                   miwWrite(root, Json::Value(c.width), cs))
          << c.json << " width=" << c.width << " commentStyle=" << cs;
    }
  }
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest, test_r5_width_counts_written_text) {
  struct Case {
    Json::Value array;
    std::string oneLine;
  };
  std::vector<Case> cases;
  Json::Value v(Json::arrayValue);
  v.append("a\"b"); // escaped quote: 6 characters written, 3 stored
  cases.push_back(Case{v, "[ \"a\\\"b\" ]"});
  v = Json::Value(Json::arrayValue);
  v.append("\xC3\xA9"); // written as "\u00e9"
  cases.push_back(Case{v, "[ \"\\u00e9\" ]"});
  v = Json::Value(Json::arrayValue);
  v.append("tab\there");
  cases.push_back(Case{v, "[ \"tab\\there\" ]"});
  v = Json::Value(Json::arrayValue);
  v.append(0.1);
  cases.push_back(Case{v, "[ 0.10000000000000001 ]"});
  cases.push_back(Case{miwParse("[true,null,-5]"), "[ true, null, -5 ]"});

  for (const Case& c : cases) {
    const Json::UInt64 width = c.oneLine.size();
    JSONTEST_ASSERT_STRING_EQUAL(c.oneLine, miwWrite(c.array, Json::Value(width)))
        << c.oneLine << " width=" << width;
    const Json::String narrower = miwWrite(c.array, Json::Value(width - 1));
    JSONTEST_ASSERT(narrower.find('\n') < narrower.size())
        << c.oneLine << " width=" << (width - 1) << " wrote " << narrower;
  }

  // Elements are measured as the other settings make the writer write them.
  Json::Value pi(Json::arrayValue);
  pi.append(3.14159);
  Json::StreamWriterBuilder b;
  b["precision"] = 3;
  b["maxInlineWidth"] = 8;
  JSONTEST_ASSERT_STRING_EQUAL("[ 3.14 ]", Json::writeString(b, pi));
  b["maxInlineWidth"] = 7;
  JSONTEST_ASSERT_STRING_EQUAL("[\n\t3.14\n]", Json::writeString(b, pi));
  b["precisionType"] = "decimal"; // 3 decimal places: 3.142
  b["maxInlineWidth"] = 9;
  JSONTEST_ASSERT_STRING_EQUAL("[ 3.142 ]", Json::writeString(b, pi));
  b["maxInlineWidth"] = 8;
  JSONTEST_ASSERT_STRING_EQUAL("[\n\t3.142\n]", Json::writeString(b, pi));

  Json::Value nan(Json::arrayValue), inf(Json::arrayValue);
  nan.append(std::numeric_limits<double>::quiet_NaN());
  inf.append(std::numeric_limits<double>::infinity());
  Json::StreamWriterBuilder s;
  s["useSpecialFloats"] = true;
  s["maxInlineWidth"] = 7;
  JSONTEST_ASSERT_STRING_EQUAL("[ NaN ]", Json::writeString(s, nan));
  s["maxInlineWidth"] = 6;
  JSONTEST_ASSERT_STRING_EQUAL("[\n\tNaN\n]", Json::writeString(s, nan));
  s["maxInlineWidth"] = 12;
  JSONTEST_ASSERT_STRING_EQUAL("[ Infinity ]", Json::writeString(s, inf));
  s["maxInlineWidth"] = 11;
  JSONTEST_ASSERT_STRING_EQUAL("[\n\tInfinity\n]", Json::writeString(s, inf));

  Json::Value utf8(Json::arrayValue);
  utf8.append("\xC3\xA9");
  Json::StreamWriterBuilder u;
  u["emitUTF8"] = true;
  u["maxInlineWidth"] = 8; // two bytes for the raw UTF-8 character
  JSONTEST_ASSERT_STRING_EQUAL("[ \"\xC3\xA9\" ]", Json::writeString(u, utf8));
  u["maxInlineWidth"] = 7;
  JSONTEST_ASSERT_STRING_EQUAL("[\n\t\"\xC3\xA9\"\n]", Json::writeString(u, utf8));

  const Json::Value nulls = miwParse("[null,null,null]");
  Json::StreamWriterBuilder d;
  d["dropNullPlaceholders"] = true;
  d["maxInlineWidth"] = 8; // each null is written as nothing
  JSONTEST_ASSERT_STRING_EQUAL("[ , ,  ]", Json::writeString(d, nulls));
  d["maxInlineWidth"] = 7;
  JSONTEST_ASSERT_STRING_EQUAL("[\n\t,\n\t,\n\t\n]", Json::writeString(d, nulls));
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest, test_r5_long_one_line_form) {
  // A one-line form of 65540 characters, more than 16 bits can count.
  const std::string s(65534, 'x');
  Json::Value arr(Json::arrayValue);
  arr.append(s);
  const std::string oneLine = "[ \"" + s + "\" ]";
  const std::string multiline = "[\n\t\"" + s + "\"\n]";
  JSONTEST_ASSERT_EQUAL(65540u, oneLine.size());
  for (const char* cs : {"All", "None"}) {
    JSONTEST_ASSERT(oneLine == miwWrite(arr, Json::Value(65540), cs))
        << "commentStyle=" << cs << " width=65540";
    for (int width : {4, 100, 65539}) {
      JSONTEST_ASSERT(multiline == miwWrite(arr, Json::Value(width), cs))
          << "commentStyle=" << cs << " width=" << width;
    }
  }
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest,
                       test_r5_excludes_indentation_name_and_comma) {
  const Json::Value root =
      miwParse("{\"a\":{\"b\":[1,2,3]},\"c\":[4,5,6],\"d\":1}");
  JSONTEST_ASSERT_STRING_EQUAL("{\n"
                               "\t\"a\" : \n"
                               "\t{\n"
                               "\t\t\"b\" : [ 1, 2, 3 ]\n"
                               "\t},\n"
                               "\t\"c\" : [ 4, 5, 6 ],\n"
                               "\t\"d\" : 1\n"
                               "}",
                               miwWrite(root, Json::Value(11)));

  // An array on its own line: the indentation before it is not counted.
  JSONTEST_ASSERT_STRING_EQUAL(
      "{\n\t\"a\" : \n\t[\n\t\t[ 1, 2 ],\n\t\t3\n\t]\n}",
      miwWrite(miwParse("{\"a\":[[1,2],3]}"), Json::Value(8)));

  // The array's own same-line comment is not counted.
  Json::Value commented;
  commented["a"] = miwParse("[1,2]");
  commented["a"].setComment("// same", Json::commentAfterOnSameLine);
  commented["b"] = 1;
  JSONTEST_ASSERT_STRING_EQUAL("{\n\t\"a\" : [ 1, 2 ], // same\n\t\"b\" : 1\n}",
                               miwWrite(commented, Json::Value(8)));
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest, test_r6_container_elements) {
  for (const char* cs : {"All", "None"}) {
    JSONTEST_ASSERT_STRING_EQUAL(
        "[\n\t{\n\t\t\"a\" : 1\n\t},\n\t2\n]",
        miwWrite(miwParse("[{\"a\":1},2]"), Json::Value(1000), cs))
        << "commentStyle=" << cs;
    JSONTEST_ASSERT_STRING_EQUAL(
        "[\n\t[ 1 ],\n\t2\n]",
        miwWrite(miwParse("[[1],2]"), Json::Value(1000), cs))
        << "commentStyle=" << cs;
    // A container element after the first one counts as well.
    JSONTEST_ASSERT_STRING_EQUAL(
        "[\n\t1,\n\t{\n\t\t\"a\" : 1\n\t}\n]",
        miwWrite(miwParse("[1,{\"a\":1}]"), Json::Value(1000), cs))
        << "commentStyle=" << cs;
    JSONTEST_ASSERT_STRING_EQUAL(
        "[\n\t1,\n\t[ 2 ],\n\t3\n]",
        miwWrite(miwParse("[1,[2],3]"), Json::Value(1000), cs))
        << "commentStyle=" << cs;
    // Empty arrays and objects do not prevent the one-line form.
    JSONTEST_ASSERT_STRING_EQUAL(
        "[ [], {}, 1 ]", miwWrite(miwParse("[[],{},1]"), Json::Value(13), cs))
        << "commentStyle=" << cs;
    JSONTEST_ASSERT_STRING_EQUAL(
        "[\n\t[],\n\t{},\n\t1\n]",
        miwWrite(miwParse("[[],{},1]"), Json::Value(12), cs))
        << "commentStyle=" << cs;
  }
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest, test_r7_each_array_decided_alone) {
  JSONTEST_ASSERT_STRING_EQUAL(
      "{\n"
      "\t\"list\" : [ 1, 2 ],\n"
      "\t\"matrix\" : \n"
      "\t[\n"
      "\t\t[ 1, 2 ],\n"
      "\t\t[ 3, 4 ]\n"
      "\t]\n"
      "}",
      miwWrite(miwParse("{\"list\":[1,2],\"matrix\":[[1,2],[3,4]]}"),
               Json::Value(20)));
  JSONTEST_ASSERT_STRING_EQUAL(
      "[\n\t[ 1, 2 ],\n\t[\n\t\t3,\n\t\t4,\n\t\t5,\n\t\t6,\n\t\t7,\n\t\t8\n\t]\n]",
      miwWrite(miwParse("[[1,2],[3,4,5,6,7,8]]"), Json::Value(12)));
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest,
                       test_r8_element_comments_force_one_per_line) {
  Json::Value root;
  root["commented"] = miwParse("[1,2]");
  root["commented"][0].setComment("// one", Json::commentAfterOnSameLine);
  root["plain"] = miwParse("[3,4]");
  root["tagged"] = miwParse("[5,6]");
  root["tagged"].setComment("// tag", Json::commentBefore);
  JSONTEST_ASSERT_STRING_EQUAL("{\n"
                               "\t\"commented\" : \n"
                               "\t[\n"
                               "\t\t1, // one\n"
                               "\t\t2\n"
                               "\t],\n"
                               "\t\"plain\" : [ 3, 4 ],\n"
                               "\t// tag\n"
                               "\t\"tagged\" : [ 5, 6 ]\n"
                               "}",
                               miwWrite(root, Json::Value(100)));

  const Json::CommentPlacement placements[] = {
      Json::commentBefore, Json::commentAfterOnSameLine, Json::commentAfter};
  for (Json::CommentPlacement placement : placements) {
    Json::Value arr = miwParse("[1,2]");
    arr[1].setComment("// two", placement);
    const Json::String out = miwWrite(arr, Json::Value(100));
    JSONTEST_ASSERT_STRING_EQUAL(miwWrite(arr, Json::Value(0)), out)
        << "placement=" << placement;
    JSONTEST_ASSERT(out.find("// two") < out.size())
        << "placement=" << placement;
  }

  // Every element is checked: a middle element, and empty [] and {} elements.
  const char* const docs[] = {"[1,2,3]", "[[],1]", "[1,{}]"};
  const int commentedIndex[] = {1, 0, 1};
  for (int d = 0; d < 3; ++d) {
    for (Json::CommentPlacement placement : placements) {
      Json::Value arr = miwParse(docs[d]);
      arr[commentedIndex[d]].setComment("// c", placement);
      const Json::String out = miwWrite(arr, Json::Value(100));
      JSONTEST_ASSERT_STRING_EQUAL(miwWrite(arr, Json::Value(0)), out)
          << docs[d] << " placement=" << placement;
      JSONTEST_ASSERT(out.find("// c") < out.size())
          << docs[d] << " placement=" << placement;
    }
  }

  // Comments after the array value itself do not prevent the one-line form.
  Json::Value after;
  after["a"] = miwParse("[1,2]");
  after["a"].setComment("// same", Json::commentAfterOnSameLine);
  after["b"] = miwParse("[3,4]");
  after["b"].setComment("// after", Json::commentAfter);
  JSONTEST_ASSERT_STRING_EQUAL("{\n"
                               "\t\"a\" : [ 1, 2 ], // same\n"
                               "\t\"b\" : [ 3, 4 ]\n"
                               "\t// after\n"
                               "}",
                               miwWrite(after, Json::Value(100)));
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest,
                       test_r9_comment_style_none_ignores_comments) {
  const Json::CommentPlacement placements[] = {
      Json::commentBefore, Json::commentAfterOnSameLine, Json::commentAfter};
  for (Json::CommentPlacement placement : placements) {
    Json::Value arr = miwParse("[1,2]");
    arr[0].setComment("// one", placement);
    for (int width : {8, 100}) {
      JSONTEST_ASSERT_STRING_EQUAL("[ 1, 2 ]",
                                   miwWrite(arr, Json::Value(width), "None"))
          << "placement=" << placement << " width=" << width;
    }
    JSONTEST_ASSERT_STRING_EQUAL("[\n\t1,\n\t2\n]",
                                 miwWrite(arr, Json::Value(7), "None"))
        << "placement=" << placement;
  }
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest,
                       test_r10_empty_indentation_unchanged) {
  const Json::Value root = miwParse("{\"a\":[1,2,3],\"b\":[[1],[2,3]]}");
  // Control: with indentation the setting changes the layout.
  JSONTEST_ASSERT_STRING_EQUAL(
      "{\n\t\"a\" : [ 1, 2, 3 ],\n\t\"b\" : \n\t[\n\t\t[ 1 ],\n\t\t[ 2, 3 ]\n\t]\n}",
      miwWrite(root, Json::Value(100)));
  for (const char* cs : {"All", "None"}) {
    for (int width : {0, 1, 7, 100}) {
      Json::StreamWriterBuilder b;
      b["indentation"] = "";
      b["commentStyle"] = cs;
      b["maxInlineWidth"] = width;
      JSONTEST_ASSERT_STRING_EQUAL("{\"a\":[1,2,3],\"b\":[[1],[2,3]]}",
                                   Json::writeString(b, root))
          << "commentStyle=" << cs << " width=" << width;
    }
  }

  // Element comments are written exactly as with maxInlineWidth 0.
  const Json::CommentPlacement placements[] = {
      Json::commentBefore, Json::commentAfterOnSameLine, Json::commentAfter};
  for (Json::CommentPlacement placement : placements) {
    Json::Value arr = miwParse("[1,2]");
    arr[0].setComment("// one", placement);
    Json::StreamWriterBuilder b;
    b["indentation"] = "";
    b["maxInlineWidth"] = 0;
    const Json::String legacy = Json::writeString(b, arr);
    JSONTEST_ASSERT(legacy.find("// one") < legacy.size())
        << "placement=" << placement;
    for (int width : {1, 7, 100}) {
      b["maxInlineWidth"] = width;
      JSONTEST_ASSERT_STRING_EQUAL(legacy, Json::writeString(b, arr))
          << "placement=" << placement << " width=" << width;
    }
  }
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest, test_r11_validate) {
  const Json::Value accepted[] = {
      Json::Value(0),
      Json::Value(1),
      Json::Value(80),
      Json::Value(80u),
      Json::Value(0u),
      Json::Value(Json::Int64(1) << 40),
      Json::Value(Json::UInt64(1) << 40),
      Json::Value(Json::UInt64(1) << 63), // above the largest Json::Int64
      Json::Value(~Json::UInt64(0)),
      Json::Value(),
  };
  for (const Json::Value& value : accepted) {
    Json::StreamWriterBuilder b;
    b["maxInlineWidth"] = value;
    Json::Value invalid;
    JSONTEST_ASSERT(b.validate(&invalid)) << value.toStyledString();
    JSONTEST_ASSERT(invalid.empty()) << value.toStyledString();
    JSONTEST_ASSERT(b.validate(nullptr)) << value.toStyledString();
  }
  {
    Json::StreamWriterBuilder b;
    b.settings_.removeMember("maxInlineWidth");
    JSONTEST_ASSERT(b.validate(nullptr));
  }

  const Json::Value rejected[] = {
      Json::Value(-1),
      Json::Value(Json::Int64(-1099511627776LL)),
      Json::Value(40.0),
      Json::Value(2.5),
      Json::Value(0.0),
      Json::Value(-0.0),
      Json::Value(true),
      Json::Value(false),
      Json::Value("40"),
      Json::Value(""),
      Json::Value(Json::arrayValue),
      Json::Value(Json::objectValue),
  };
  for (const Json::Value& value : rejected) {
    Json::StreamWriterBuilder b;
    b["maxInlineWidth"] = value;
    Json::Value invalid;
    JSONTEST_ASSERT(!b.validate(&invalid)) << value.toStyledString();
    JSONTEST_ASSERT_EQUAL(1u, invalid.size()) << value.toStyledString();
    JSONTEST_ASSERT(invalid.isMember("maxInlineWidth"))
        << value.toStyledString();
    JSONTEST_ASSERT(invalid["maxInlineWidth"] == value)
        << value.toStyledString();
    JSONTEST_ASSERT(!b.validate(nullptr)) << value.toStyledString();
  }
}

JSONTEST_FIXTURE_LOCAL(MaxInlineWidthTest, test_r12_writer_rejects_invalid) {
  const Json::Value rejected[] = {
      Json::Value(-1),       Json::Value(40.0), Json::Value(2.5),
      Json::Value(true),     Json::Value("40"), Json::Value(Json::arrayValue),
      Json::Value(Json::objectValue),
      Json::Value(Json::Int64(-1099511627776LL)),
      Json::Value(false),    Json::Value(""),   Json::Value(0.0),
  };
  const Json::String message = "maxInlineWidth must be a non-negative integer";
  for (const Json::Value& value : rejected) {
    Json::StreamWriterBuilder b;
    b["maxInlineWidth"] = value;
    bool threw = false;
    try {
      std::unique_ptr<Json::StreamWriter> writer(b.newStreamWriter());
    } catch (const Json::RuntimeError& e) {
      threw = true;
      JSONTEST_ASSERT_STRING_EQUAL(message, e.what()) << value.toStyledString();
    } catch (const std::exception& e) {
      threw = true;
      JSONTEST_ASSERT(false) << "wrong exception type for "
                             << value.toStyledString() << ": " << e.what();
    }
    JSONTEST_ASSERT(threw) << value.toStyledString();
  }

  const Json::Value accepted[] = {
      Json::Value(0), Json::Value(7u), Json::Value(0u),
      Json::Value(Json::UInt64(1) << 40),
      Json::Value(Json::Int64(1) << 40), Json::Value(~Json::UInt64(0)),
      Json::Value()};
  for (const Json::Value& value : accepted) {
    Json::StreamWriterBuilder b;
    b["maxInlineWidth"] = value;
    bool threw = false;
    try {
      std::unique_ptr<Json::StreamWriter> writer(b.newStreamWriter());
    } catch (const std::exception&) {
      threw = true;
    }
    JSONTEST_ASSERT(!threw) << value.toStyledString();
  }
}
