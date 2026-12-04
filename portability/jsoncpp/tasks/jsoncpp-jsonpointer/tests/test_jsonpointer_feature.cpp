// Tests for Json::Value::resolvePointer (RFC 6901 JSON Pointer lookup).

struct JsonPointerTest : JsonTest::TestCase {
  static Json::Value doc(const char* text) {
    Json::CharReaderBuilder builder;
    std::unique_ptr<Json::CharReader> reader(builder.newCharReader());
    Json::Value root;
    Json::String errs;
    reader->parse(text, text + strlen(text), &root, &errs);
    return root;
  }

  // The what() of the Json::LogicError resolvePointer throws, or a note saying
  // what happened instead.
  static Json::String errorOf(const Json::Value& root,
                              const Json::String& pointer) {
    try {
      root.resolvePointer(pointer);
    } catch (const Json::LogicError& e) {
      return e.what();
    } catch (const std::exception& e) {
      return Json::String("<other exception> ") + e.what();
    }
    return "<no exception>";
  }
};

struct JsonPointerCase {
  const char* pointer;
  const Json::Value* expected;
};

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r1_empty_pointer_returns_self) {
  const Json::Value values[] = {Json::Value(),
                                Json::Value(true),
                                Json::Value(7),
                                Json::Value(5u),
                                Json::Value(Json::UInt64(1) << 63),
                                Json::Value(1.5),
                                Json::Value("text"),
                                Json::Value(Json::objectValue),
                                Json::Value(Json::arrayValue),
                                doc("{\"\": 1, \"a\": 2}"),
                                doc("[1, 2]")};
  int i = 0;
  for (const Json::Value& v : values) {
    JSONTEST_ASSERT(v.resolvePointer("") == &v) << "value #" << i;
    ++i;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r2_finds_object_members) {
  const Json::Value root =
      doc("{\"name\": \"x\", \"nested\": {\"deep\": {\"leaf\": true}},"
          " \"n\": null}");
  const JsonPointerCase cases[] = {
      {"/name", &root["name"]},
      {"/nested", &root["nested"]},
      {"/nested/deep", &root["nested"]["deep"]},
      {"/nested/deep/leaf", &root["nested"]["deep"]["leaf"]},
      {"/n", &root["n"]},
  };
  for (const JsonPointerCase& c : cases) {
    JSONTEST_ASSERT(c.expected != &Json::Value::nullSingleton()) << c.pointer;
    JSONTEST_ASSERT(root.resolvePointer(c.pointer) == c.expected) << c.pointer;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r2_missing_member_returns_null) {
  const Json::Value root =
      doc("{\"name\": \"x\", \"nested\": {\"deep\": {\"leaf\": true}}}");
  const char* pointers[] = {"/missing",          "/nested/missing",
                            "/nested/deep/leaf2", "/Name",
                            "/name ",             "/nested/",
                            "/nested//deep",      "/nested/deep/nope",
                            "/name\n",            "/name\r\n",
                            "/name\r",            "/nested/deep/leaf\n"};
  for (const char* p : pointers) {
    JSONTEST_ASSERT(root.resolvePointer(p) == nullptr) << p;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r2_empty_member_names) {
  const Json::Value root =
      doc("{\"\": {\"\": 7, \"x\": 8}, \"a\": {\"\": 9, \"b\": 10}}");
  const JsonPointerCase cases[] = {
      {"/", &root[""]},
      {"//", &root[""][""]},
      {"//x", &root[""]["x"]},
      {"/a", &root["a"]},
      {"/a/", &root["a"][""]},
  };
  for (const JsonPointerCase& c : cases) {
    JSONTEST_ASSERT(c.expected != &Json::Value::nullSingleton()) << c.pointer;
    JSONTEST_ASSERT(root.resolvePointer(c.pointer) == c.expected) << c.pointer;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r2_numeric_member_names) {
  const Json::Value root = doc(
      "{\"0\": \"zero\", \"01\": \"lead\", \"-\": \"dash\", \"10\": \"ten\"}");
  const JsonPointerCase cases[] = {
      {"/0", &root["0"]},
      {"/01", &root["01"]},
      {"/-", &root["-"]},
      {"/10", &root["10"]},
      {"/1", nullptr},
  };
  for (const JsonPointerCase& c : cases) {
    JSONTEST_ASSERT(c.expected != &Json::Value::nullSingleton()) << c.pointer;
    JSONTEST_ASSERT(root.resolvePointer(c.pointer) == c.expected) << c.pointer;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r2_member_names_with_embedded_nul) {
  Json::Value root(Json::objectValue);
  root[Json::String("a\0b", 3)] = 1;
  root["a"] = 2;
  root[Json::String("a\0/b", 4)] = 3;
  const Json::Value& croot = root;
  const Json::Value* expected = croot.find(Json::String("a\0b", 3));
  JSONTEST_ASSERT(expected != nullptr);
  JSONTEST_ASSERT(croot.resolvePointer(Json::String("/a\0b", 4)) == expected);
  JSONTEST_ASSERT(croot.resolvePointer(Json::String("/a\0c", 4)) == nullptr);
  // A NUL before an escape: the token decodes to "a\0/b", not "a".
  const Json::Value* escaped = croot.find(Json::String("a\0/b", 4));
  JSONTEST_ASSERT(escaped != nullptr);
  JSONTEST_ASSERT(croot.resolvePointer(Json::String("/a\0~1b", 6)) == escaped);
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r2_missing_member_not_created) {
  Json::Value root =
      doc("{\"a\": {\"b\": 1}, \"n\": null, \"list\": [1, 2, 3]}");
  const Json::Value original = root;
  const Json::Value& croot = root;
  const char* pointers[] = {"/missing", "/a/missing", "/a/",     "/missing/x",
                            "/n/x",     "/list/3",    "/list/7", "/list/3/x"};
  for (const char* p : pointers) {
    JSONTEST_ASSERT(croot.resolvePointer(p) == nullptr) << p;
    JSONTEST_ASSERT(root == original) << p;
    JSONTEST_ASSERT(croot.resolvePointer(p) == nullptr) << p << " (again)";
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r2_same_member_as_path) {
  const Json::Value root = doc("{\"name\": \"x\", \"0\": 3,"
                               " \"nested\": {\"deep\": {\"leaf\": true}}}");
  struct PathCase {
    const char* pointer;
    const char* path;
  };
  const PathCase found[] = {
      {"", "."},
      {"/name", ".name"},
      {"/0", ".0"},
      {"/nested/deep", ".nested.deep"},
      {"/nested/deep/leaf", ".nested.deep.leaf"},
  };
  for (const PathCase& c : found) {
    const Json::Value* viaPath = &Json::Path(c.path).resolve(root);
    JSONTEST_ASSERT(viaPath != &Json::Value::nullSingleton()) << c.path;
    JSONTEST_ASSERT(root.resolvePointer(c.pointer) == viaPath) << c.pointer;
  }
  const PathCase missing[] = {
      {"/nope", ".nope"},
      {"/nested/nope", ".nested.nope"},
      {"/nested/deep/nope", ".nested.deep.nope"},
  };
  for (const PathCase& c : missing) {
    JSONTEST_ASSERT(&Json::Path(c.path).resolve(root) ==
                    &Json::Value::nullSingleton())
        << c.path;
    JSONTEST_ASSERT(root.resolvePointer(c.pointer) == nullptr) << c.pointer;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r3_decodes_escapes) {
  const Json::Value root =
      doc("{\"a/b\": 1, \"m~n\": 2, \"~1\": 3, \"/0\": 4, \"~/\": 5,"
          " \"a\": {\"b\": 6}, \"~\": 7, \"/\": 8, \"~~\": 9, \"m\": 10,"
          " \"~0\": 11, \"~00\": 12}");
  const JsonPointerCase cases[] = {
      {"/a~1b", &root["a/b"]}, {"/m~0n", &root["m~n"]}, {"/~01", &root["~1"]},
      {"/~10", &root["/0"]},   {"/~0~1", &root["~/"]},  {"/~0", &root["~"]},
      {"/~1", &root["/"]},     {"/~0~0", &root["~~"]},  {"/~00", &root["~0"]},
      {"/~000", &root["~00"]},
  };
  for (const JsonPointerCase& c : cases) {
    JSONTEST_ASSERT(c.expected != &Json::Value::nullSingleton()) << c.pointer;
    JSONTEST_ASSERT(root.resolvePointer(c.pointer) == c.expected) << c.pointer;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r3_decodes_escapes_in_every_token) {
  const Json::Value root =
      doc("{\"a/b\": {\"c\": 1, \"m~n\": {\"x\": 2}}, \"~\": [{\"/\": 3}],"
          " \"a~1b\": {\"c\": 4}, \"a\": {\"b\": {\"c\": 5}}}");
  const JsonPointerCase cases[] = {
      {"/a~1b/c", &root["a/b"]["c"]},
      {"/a~1b/m~0n/x", &root["a/b"]["m~n"]["x"]},
      {"/~0/0/~1", &root["~"][0]["/"]},
  };
  for (const JsonPointerCase& c : cases) {
    JSONTEST_ASSERT(c.expected != &Json::Value::nullSingleton()) << c.pointer;
    JSONTEST_ASSERT(root.resolvePointer(c.pointer) == c.expected) << c.pointer;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r4_finds_array_elements) {
  const Json::Value root =
      doc("{\"list\": [10, [20, 21], {\"k\": 30}, 13, 14, 15, 16, 17, 18,"
          " 19, 110, 111]}");
  const Json::Value& list = root["list"];
  const JsonPointerCase cases[] = {
      {"/list/0", &list[0]},        {"/list/1", &list[1]},
      {"/list/1/0", &list[1][0]},   {"/list/1/1", &list[1][1]},
      {"/list/2/k", &list[2]["k"]}, {"/list/9", &list[9]},
      {"/list/10", &list[10]},      {"/list/11", &list[11]},
  };
  for (const JsonPointerCase& c : cases) {
    JSONTEST_ASSERT(c.expected != &Json::Value::nullSingleton()) << c.pointer;
    JSONTEST_ASSERT(root.resolvePointer(c.pointer) == c.expected) << c.pointer;
  }
  const Json::Value top = doc("[\"x\", \"y\"]");
  JSONTEST_ASSERT(top.resolvePointer("/0") == &top[0]);
  JSONTEST_ASSERT(top.resolvePointer("/1") == &top[1]);
  const Json::Value nulls = doc("[null, 1, [null]]");
  JSONTEST_ASSERT(nulls.resolvePointer("/0") == &nulls[0]);
  JSONTEST_ASSERT(nulls.resolvePointer("/2/0") == &nulls[2][0]);
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r4_rejects_noncanonical_indices) {
  const Json::Value root =
      doc("{\"list\": [10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21]}");
  const char* tokens[] = {"01", "00",  "001", "010", "-",   "-1",
                          "+1", " 1",  "1 ",  "1a",  "a",   "",
                          "0x1", "1.0", "1e1", "~0",  "~1",  ":",
                          "1:"};
  for (const char* t : tokens) {
    const Json::String pointer = Json::String("/list/") + t;
    JSONTEST_ASSERT(root.resolvePointer(pointer) == nullptr) << pointer;
  }
  // A NUL inside a token is a non-digit character, not the end of the token.
  const Json::String nulTokens[] = {Json::String("\0", 1),
                                    Json::String("1\0", 2),
                                    Json::String("1\0x", 3),
                                    Json::String("\0" "1", 2)};
  for (const Json::String& t : nulTokens) {
    const Json::String pointer = Json::String("/list/") + t;
    JSONTEST_ASSERT(root.resolvePointer(pointer) == nullptr) << pointer;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r4_out_of_range_indices) {
  const Json::Value root = doc("{\"list\": [1, 2, 3], \"empty\": []}");
  const char* pointers[] = {"/list/3",
                            "/list/4",
                            "/list/4294967295",
                            "/list/4294967296",
                            "/list/4294967297",
                            "/list/18446744073709551616",
                            "/list/18446744073709551617",
                            "/list/99999999999999999999999",
                            "/empty/0"};
  for (const char* p : pointers) {
    JSONTEST_ASSERT(root.resolvePointer(p) == nullptr) << p;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r4_large_indices_below_size) {
  // A sparse array: its size() is the highest index plus one, here maxUInt.
  Json::Value arr(Json::arrayValue);
  const Json::ArrayIndex indices[] = {999999999u,  1000000000u, 2147483647u,
                                      2147483648u, 3000000000u, 4294967289u,
                                      4294967290u, 4294967293u, 4294967294u};
  for (Json::ArrayIndex i : indices)
    arr[i] = Json::Value(i);
  const Json::Value& carr = arr;
  JSONTEST_ASSERT(carr.size() == Json::Value::maxUInt);
  for (Json::ArrayIndex i : indices) {
    const Json::String pointer = "/" + std::to_string(i);
    const Json::Value* expected = &carr[i];
    JSONTEST_ASSERT(expected->asUInt() == i) << pointer;
    JSONTEST_ASSERT(carr.resolvePointer(pointer) == expected) << pointer;
  }
  const char* missing[] = {"/4294967295", "/4294967296", "/42949672940"};
  for (const char* p : missing) {
    JSONTEST_ASSERT(carr.resolvePointer(p) == nullptr) << p;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r4_same_element_as_path) {
  const Json::Value root = doc("{\"list\": [10, [20, 21], {\"k\": 30}]}");
  struct PathCase {
    const char* pointer;
    const char* path;
  };
  const PathCase found[] = {
      {"/list/0", ".list[0]"},
      {"/list/1/1", ".list[1][1]"},
      {"/list/2/k", ".list[2].k"},
  };
  for (const PathCase& c : found) {
    const Json::Value* viaPath = &Json::Path(c.path).resolve(root);
    JSONTEST_ASSERT(viaPath != &Json::Value::nullSingleton()) << c.path;
    JSONTEST_ASSERT(root.resolvePointer(c.pointer) == viaPath) << c.pointer;
  }
  const PathCase missing[] = {
      {"/list/3", ".list[3]"},
      {"/list/1/5", ".list[1][5]"},
      {"/list/2/z", ".list[2].z"},
  };
  for (const PathCase& c : missing) {
    JSONTEST_ASSERT(&Json::Path(c.path).resolve(root) ==
                    &Json::Value::nullSingleton())
        << c.path;
    JSONTEST_ASSERT(root.resolvePointer(c.pointer) == nullptr) << c.pointer;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r5_scalars_have_no_children) {
  Json::Value root =
      doc("{\"s\": \"text\", \"i\": 42, \"d\": 1.5, \"t\": true,"
          " \"f\": false, \"n\": null}");
  root["u"] = Json::Value(4294967295u);
  JSONTEST_ASSERT(root["u"].type() == Json::uintValue);
  const char* pointers[] = {"/s/0", "/s/t", "/s/", "/i/0", "/d/0", "/t/0",
                            "/f/x", "/n/0", "/n/a", "/n/",  "/u/0", "/u/a"};
  for (const char* p : pointers) {
    bool threw = false;
    const Json::Value* got = &root;
    try {
      got = root.resolvePointer(p);
    } catch (const std::exception&) {
      threw = true;
    }
    JSONTEST_ASSERT(!threw) << p;
    JSONTEST_ASSERT(got == nullptr) << p;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r5_scalar_roots_have_no_children) {
  struct RootCase {
    Json::Value root;
    const char* pointer;
  };
  const RootCase cases[] = {
      {Json::Value(), "/a"},       {Json::Value(), "/0"},
      {Json::Value(), "/"},        {Json::Value(5), "/0"},
      {Json::Value(-1), "/a"},     {Json::Value(2.5), "/0"},
      {Json::Value("abc"), "/0"},  {Json::Value("abc"), "/"},
      {Json::Value(true), "/0"},   {Json::Value(false), "/x/y"},
      {Json::Value(5u), "/0"},     {Json::Value(5u), "/a"},
      {Json::Value(Json::UInt64(1) << 63), "/"},
  };
  for (const RootCase& c : cases) {
    bool threw = false;
    const Json::Value* got = &c.root;
    try {
      got = c.root.resolvePointer(c.pointer);
    } catch (const std::exception&) {
      threw = true;
    }
    JSONTEST_ASSERT(!threw) << c.root.toStyledString() << c.pointer;
    JSONTEST_ASSERT(got == nullptr) << c.root.toStyledString() << c.pointer;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r6_rejects_missing_leading_slash) {
  const Json::Value root = doc("{\"a\": {\"b\": 1}, \"0\": 2, \"\": 3}");
  const Json::String expected =
      "in Json::Value::resolvePointer(): pointer must be empty or start "
      "with '/'";
  // The leading '/' is checked before the '~' escapes, and a leading NUL is a
  // character, not an empty pointer.
  const Json::String pointers[] = {
      "a",  "a/b", "#/a", " /a", "0",  ".a",
      "~0", "\\/a", "a~2", "~",  "~2", "x/~",
      Json::String("\0", 1), Json::String("\0x", 2), Json::String("\0/a", 3)};
  for (const Json::String& p : pointers) {
    const Json::String got = errorOf(root, p);
    JSONTEST_ASSERT(got == expected) << p << " -> " << got;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r6_rejects_invalid_tilde) {
  const Json::Value root =
      doc("{\"~\": 1, \"a~\": 2, \"~2\": 3, \"~a\": 4, \"ok\": {\"~\": 5}}");
  const Json::String expected =
      "in Json::Value::resolvePointer(): '~' must be followed by '0' or '1'";
  const char* pointers[] = {"/~",    "/a~",   "/~2",  "/~a",  "/a~/b",
                            "/~~0",  "/~-",   "/ok/~", "/~01~", "/~/x",
                            "/x/~3", "/~0~"};
  for (const char* p : pointers) {
    const Json::String got = errorOf(root, p);
    JSONTEST_ASSERT(got == expected) << p << " -> " << got;
  }
  // A NUL does not end the pointer: a bad '~' after it is still rejected.
  const Json::String nulPointers[] = {Json::String("/a\0~2", 5),
                                      Json::String("/\0~", 3),
                                      Json::String("/ok/\0/~x", 8),
                                      Json::String("/~\0x", 4),
                                      Json::String("/~\0", 3)};
  for (const Json::String& p : nulPointers) {
    const Json::String got = errorOf(root, p);
    JSONTEST_ASSERT(got == expected) << p << " -> " << got;
  }
}

JSONTEST_FIXTURE_LOCAL(JsonPointerTest, test_r6_checks_whole_pointer_first) {
  const Json::String tilde =
      "in Json::Value::resolvePointer(): '~' must be followed by '0' or '1'";
  const Json::String slash =
      "in Json::Value::resolvePointer(): pointer must be empty or start "
      "with '/'";
  struct RootCase {
    Json::Value root;
    const char* pointer;
    const Json::String* expected;
  };
  const RootCase cases[] = {
      {Json::Value(), "/missing/~2", &tilde},
      {doc("{\"a\": 1}"), "/nope/x~", &tilde},
      {doc("{\"a\": 1}"), "/a/b/~", &tilde},
      {Json::Value(3), "/a/~", &tilde},
      {Json::Value(5u), "/a/~", &tilde},
      {Json::Value(true), "/~2", &tilde},
      {Json::Value(1.5), "/~2", &tilde},
      {Json::Value(true), "x", &slash},
      {Json::Value(1.5), "x", &slash},
      {doc("[1]"), "/5/~3", &tilde},
      {doc("[1]"), "/01/~", &tilde},
      {Json::Value(), "x", &slash},
      {Json::Value("s"), "s", &slash},
      {doc("[1]"), "0", &slash},
      {Json::Value("s"), "/~2", &tilde},
      {Json::Value("s"), "/a/~", &tilde},
      {Json::Value(""), "/~2", &tilde},
      {Json::Value(Json::objectValue), "x", &slash},
      {Json::Value(Json::objectValue), "/~2", &tilde},
      {Json::Value(Json::arrayValue), "x", &slash},
      {Json::Value(Json::arrayValue), "/~2", &tilde},
      {Json::Value(Json::arrayValue), "/0/~", &tilde},
  };
  for (const RootCase& c : cases) {
    const Json::String got = errorOf(c.root, c.pointer);
    JSONTEST_ASSERT(got == *c.expected) << c.pointer << " -> " << got;
  }
}
