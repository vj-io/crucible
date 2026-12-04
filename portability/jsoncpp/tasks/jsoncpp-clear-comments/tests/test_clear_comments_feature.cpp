// Hidden tests for Json::Value::countComments() and Json::Value::clearComments().
// Included at the end of main.cpp, so jsontest.h and <json/json.h> are visible.

#include <cstddef>
#include <type_traits>
#include <utility>

struct ClearCommentsTest : JsonTest::TestCase {
  // A tree holding 9 comments, 1 of them on the root itself:
  //   root (object)              before
  //     "a" (array)              same line
  //       [0] 1                  before, after
  //       [1] (object)           -
  //         "deep" (array)       after
  //           [0] "x"            before, same line, after
  //     "b" "s"                  -
  //     "c" null                 after
  static Json::Value makeTree() {
    Json::Value root(Json::objectValue);
    root.setComment(Json::String("// root before"), Json::commentBefore);
    Json::Value& a = root["a"];
    a = Json::Value(Json::arrayValue);
    a.setComment(Json::String("// a same line"), Json::commentAfterOnSameLine);
    a.append(1);
    a[0].setComment(Json::String("// a0 before"), Json::commentBefore);
    a[0].setComment(Json::String("/* a0 after */"), Json::commentAfter);
    a.append(Json::Value(Json::objectValue));
    Json::Value& deep = a[1]["deep"];
    deep = Json::Value(Json::arrayValue);
    deep.setComment(Json::String("// deep after"), Json::commentAfter);
    deep.append("x");
    deep[0].setComment(Json::String("// x before"), Json::commentBefore);
    deep[0].setComment(Json::String("/* x same line */"),
                       Json::commentAfterOnSameLine);
    deep[0].setComment(Json::String("// x after"), Json::commentAfter);
    root["b"] = "s";
    root["c"] = Json::Value();
    root["c"].setComment(Json::String("// c after"), Json::commentAfter);
    return root;
  }

  // True if v or any value inside it has a comment in any placement.
  static bool anyComment(const Json::Value& v) {
    if (v.hasComment(Json::commentBefore) ||
        v.hasComment(Json::commentAfterOnSameLine) ||
        v.hasComment(Json::commentAfter))
      return true;
    for (const Json::Value& child : v) {
      if (anyComment(child))
        return true;
    }
    return false;
  }

  static bool hasOwnComment(const Json::Value& v) {
    return v.hasComment(Json::commentBefore) ||
           v.hasComment(Json::commentAfterOnSameLine) ||
           v.hasComment(Json::commentAfter);
  }

  // A value nested `levels` containers deep (arrays and objects in turn),
  // with one comment on every level, the innermost scalar included. Built in
  // place, so a chain over 1000 levels deep costs no repeated copies.
  static Json::Value makeChain(int levels) {
    Json::Value root;
    Json::Value* cur = &root;
    for (int i = 0; i < levels; ++i) {
      const bool makeArray = i % 2 == 0;
      *cur = Json::Value(makeArray ? Json::arrayValue : Json::objectValue);
      cur->setComment(Json::String("// level"), Json::commentBefore);
      cur = makeArray ? &cur->append(Json::Value()) : &(*cur)["k"];
    }
    *cur = Json::Value(1);
    cur->setComment(Json::String("// leaf"), Json::commentAfter);
    return root;
  }

  // An array holding 5 comments, 1 of them on the array itself, the rest on
  // empty containers inside it:
  //   root (array)               before
  //     [0] []                   before, same line
  //     [1] {}                   after
  //     [2] (object)             -
  //       "k" {}                 before
  static Json::Value makeEmptyChildren() {
    Json::Value root(Json::arrayValue);
    root.setComment(Json::String("// root"), Json::commentBefore);
    Json::Value& e = root.append(Json::Value(Json::arrayValue));
    e.setComment(Json::String("// e before"), Json::commentBefore);
    e.setComment(Json::String("/* e same line */"),
                 Json::commentAfterOnSameLine);
    Json::Value& o = root.append(Json::Value(Json::objectValue));
    o.setComment(Json::String("// o after"), Json::commentAfter);
    Json::Value& holder = root.append(Json::Value(Json::objectValue));
    holder["k"] = Json::Value(Json::objectValue);
    holder["k"].setComment(Json::String("// k before"), Json::commentBefore);
    return root;
  }

  // Removes every comment without clearComments, one placement at a time.
  static void stripByHand(Json::Value& v) {
    v.setComment(Json::String(), Json::commentBefore);
    v.setComment(Json::String(), Json::commentAfterOnSameLine);
    v.setComment(Json::String(), Json::commentAfter);
    for (Json::Value& child : v)
      stripByHand(child);
  }

  // Overload resolution picks the first only if clearComments() can be
  // called on a T lvalue.
  template <typename T>
  static auto clearProbe(int)
      -> decltype(void(std::declval<T&>().clearComments()), std::true_type());
  template <typename T> static std::false_type clearProbe(...);

  // Overload resolution picks the first only if the address of the member
  // function can be taken as the pointer-to-member type P.
  template <typename P>
  static auto countAs(int)
      -> decltype(void(static_cast<P>(&Json::Value::countComments)),
                  std::true_type());
  template <typename P> static std::false_type countAs(...);
  template <typename P>
  static auto clearAs(int)
      -> decltype(void(static_cast<P>(&Json::Value::clearComments)),
                  std::true_type());
  template <typename P> static std::false_type clearAs(...);
};

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r1_count_returns_size_t) {
  const Json::Value v;
  JSONTEST_ASSERT(
      (std::is_same<decltype(v.countComments(true)), std::size_t>::value));
  JSONTEST_ASSERT(
      (std::is_same<decltype(v.countComments()), std::size_t>::value));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r1_count_default_not_recursive) {
  const Json::Value tree = makeTree();
  JSONTEST_ASSERT_EQUAL(1u, tree.countComments());
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r1_count_takes_bool) {
  typedef std::size_t (Json::Value::*ConstBool)(bool) const;
  typedef std::size_t (Json::Value::*MutableBool)(bool);
  JSONTEST_ASSERT(decltype(countAs<ConstBool>(0))::value);
  // countComments is const, so it is not a member function of the second type.
  JSONTEST_ASSERT(!decltype(countAs<MutableBool>(0))::value);
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r2_clear_takes_bool) {
  typedef std::size_t (Json::Value::*MutableBool)(bool);
  typedef std::size_t (Json::Value::*ConstBool)(bool) const;
  JSONTEST_ASSERT(decltype(clearAs<MutableBool>(0))::value);
  JSONTEST_ASSERT(!decltype(clearAs<ConstBool>(0))::value);
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r2_no_argument_same_as_false) {
  Json::Value arr(Json::arrayValue);
  arr.append(1);
  arr[0].setComment(Json::String("// element"), Json::commentBefore);
  arr.setComment(Json::String("// b"), Json::commentBefore);
  arr.setComment(Json::String("/* s */"), Json::commentAfterOnSameLine);
  arr.setComment(Json::String("// a"), Json::commentAfter);
  JSONTEST_ASSERT_EQUAL(3u, arr.clearComments());
  JSONTEST_ASSERT(!hasOwnComment(arr));
  const Json::Value& a = arr;
  JSONTEST_ASSERT_STRING_EQUAL("// element",
                               a[0].getComment(Json::commentBefore));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r2_clear_returns_size_t) {
  Json::Value v;
  JSONTEST_ASSERT(
      (std::is_same<decltype(v.clearComments(true)), std::size_t>::value));
  JSONTEST_ASSERT(
      (std::is_same<decltype(v.clearComments()), std::size_t>::value));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r2_clear_default_not_recursive) {
  Json::Value tree = makeTree();
  JSONTEST_ASSERT_EQUAL(1u, tree.clearComments());
  JSONTEST_ASSERT(!tree.hasComment(Json::commentBefore));
  const Json::Value& a = tree["a"];
  JSONTEST_ASSERT_STRING_EQUAL("// a same line",
                               a.getComment(Json::commentAfterOnSameLine));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r2_clear_not_callable_on_const) {
  typedef decltype(clearProbe<Json::Value>(0)) OnMutable;
  typedef decltype(clearProbe<const Json::Value>(0)) OnConst;
  JSONTEST_ASSERT(OnMutable::value);
  JSONTEST_ASSERT(!OnConst::value);
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r3_each_placement_counts_once) {
  struct Case {
    const char* name;
    bool before;
    bool sameLine;
    bool after;
    std::size_t expected;
  };
  const Case cases[] = {
      {"none", false, false, false, 0},
      {"before", true, false, false, 1},
      {"same line", false, true, false, 1},
      {"after", false, false, true, 1},
      {"before+after", true, false, true, 2},
      {"all three", true, true, true, 3},
  };
  for (const Case& c : cases) {
    Json::Value v(42);
    if (c.before)
      v.setComment(Json::String("// b"), Json::commentBefore);
    if (c.sameLine)
      v.setComment(Json::String("/* s */"), Json::commentAfterOnSameLine);
    if (c.after)
      v.setComment(Json::String("// a"), Json::commentAfter);
    JSONTEST_ASSERT(v.countComments(false) == c.expected) << c.name;
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r3_empty_comment_not_counted) {
  Json::Value v("text");
  v.setComment(Json::String(""), Json::commentBefore);
  JSONTEST_ASSERT_EQUAL(0u, v.countComments(false));

  Json::Value w(true);
  w.setComment(Json::String("// gone"), Json::commentAfter);
  w.setComment(Json::String(""), Json::commentAfter);
  w.setComment(Json::String("// kept"), Json::commentBefore);
  JSONTEST_ASSERT_EQUAL(1u, w.countComments(false));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r3_bare_delimiter_counts) {
  Json::Value v(1);
  v.setComment(Json::String("//"), Json::commentBefore);
  JSONTEST_ASSERT(v.hasComment(Json::commentBefore));
  JSONTEST_ASSERT_EQUAL(1u, v.countComments(false));

  Json::Value w(1);
  w.setComment(Json::String("/"), Json::commentAfter);
  JSONTEST_ASSERT(w.hasComment(Json::commentAfter));
  JSONTEST_ASSERT_EQUAL(1u, w.countComments(false));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r3_empty_block_comment_counts) {
  Json::Value v(1);
  v.setComment(Json::String("/**/"), Json::commentBefore);
  v.setComment(Json::String("/* */"), Json::commentAfter);
  JSONTEST_ASSERT(v.hasComment(Json::commentBefore));
  JSONTEST_ASSERT(v.hasComment(Json::commentAfter));
  JSONTEST_ASSERT_EQUAL(2u, v.countComments(false));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r3_identical_text_counts_each) {
  Json::Value v(5);
  v.setComment(Json::String("// same"), Json::commentBefore);
  v.setComment(Json::String("// same"), Json::commentAfterOnSameLine);
  v.setComment(Json::String("// same"), Json::commentAfter);
  JSONTEST_ASSERT_EQUAL(3u, v.countComments(false));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r3_multiline_comment_counts_once) {
  Json::Value v(2);
  v.setComment(Json::String("// one\n// two\n// three"), Json::commentBefore);
  v.setComment(Json::String("/* a\n   b */"), Json::commentAfter);
  JSONTEST_ASSERT_EQUAL(2u, v.countComments(false));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r4_count_ignores_descendants) {
  const Json::Value tree = makeTree();
  JSONTEST_ASSERT_EQUAL(1u, tree.countComments(false));

  Json::Value arr(Json::arrayValue);
  arr.append(1);
  arr[0].setComment(Json::String("// child"), Json::commentBefore);
  JSONTEST_ASSERT_EQUAL(0u, arr.countComments(false));

  Json::Value obj(Json::objectValue);
  obj["k"] = 2;
  obj["k"].setComment(Json::String("// child"), Json::commentAfter);
  obj.setComment(Json::String("// own"), Json::commentAfterOnSameLine);
  JSONTEST_ASSERT_EQUAL(1u, obj.countComments(false));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r5_count_array_elements) {
  Json::Value arr(Json::arrayValue);
  arr.append(1);
  arr.append("two");
  arr.append(Json::Value());
  arr[0].setComment(Json::String("// one"), Json::commentBefore);
  arr[2].setComment(Json::String("// three"), Json::commentAfter);
  arr[2].setComment(Json::String("/* three */"), Json::commentAfterOnSameLine);
  JSONTEST_ASSERT_EQUAL(3u, arr.countComments(true));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r5_count_object_members) {
  Json::Value obj(Json::objectValue);
  obj["x"] = 1;
  obj["y"] = 2.5;
  obj["x"].setComment(Json::String("// x"), Json::commentBefore);
  obj["y"].setComment(Json::String("// y"), Json::commentAfter);
  obj.setComment(Json::String("// obj"), Json::commentBefore);
  JSONTEST_ASSERT_EQUAL(3u, obj.countComments(true));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r5_count_at_every_depth) {
  const Json::Value tree = makeTree();
  JSONTEST_ASSERT_EQUAL(9u, tree.countComments(true));

  // Only the innermost value of a four-level nest has a comment.
  Json::Value nest(Json::arrayValue);
  nest[0] = Json::Value(Json::objectValue);
  nest[0]["k"] = Json::Value(Json::arrayValue);
  nest[0]["k"][0] = Json::Value(Json::objectValue);
  nest[0]["k"][0]["leaf"] = 7;
  nest[0]["k"][0]["leaf"].setComment(Json::String("// leaf"),
                                     Json::commentBefore);
  JSONTEST_ASSERT_EQUAL(1u, nest.countComments(true));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r5_count_deep_nesting) {
  const Json::Value chain = makeChain(1200);
  JSONTEST_ASSERT_EQUAL(1201u, chain.countComments(true));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r5_count_member_name_with_nul) {
  Json::Value obj(Json::objectValue);
  const Json::String name("a\0b", 3);
  obj[name] = 1;
  obj[name].setComment(Json::String("// nul"), Json::commentBefore);
  JSONTEST_ASSERT_EQUAL(1u, obj.countComments(true));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r5_count_over_65535) {
  // 22000 elements with 3 comments each: 66000, more than 16 bits can hold.
  Json::Value arr(Json::arrayValue);
  arr.resize(22000);
  for (Json::Value& e : arr) {
    e.setComment(Json::String("// b"), Json::commentBefore);
    e.setComment(Json::String("/* s */"), Json::commentAfterOnSameLine);
    e.setComment(Json::String("// a"), Json::commentAfter);
  }
  JSONTEST_ASSERT_EQUAL(66000u, arr.countComments(true));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r5_count_empty_child_containers) {
  const Json::Value v = makeEmptyChildren();
  JSONTEST_ASSERT_EQUAL(5u, v.countComments(true));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r6_non_recursive_clears_own) {
  Json::Value tree = makeTree();
  tree.setComment(Json::String("// same"), Json::commentAfterOnSameLine);
  tree.setComment(Json::String("// after"), Json::commentAfter);
  tree.clearComments(false);
  const Json::CommentPlacement placements[] = {
      Json::commentBefore, Json::commentAfterOnSameLine, Json::commentAfter};
  for (Json::CommentPlacement p : placements) {
    JSONTEST_ASSERT(!tree.hasComment(p)) << "placement " << int(p);
    JSONTEST_ASSERT(tree.getComment(p).empty()) << "placement " << int(p);
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r6_recursive_clears_own) {
  Json::Value v(3);
  v.setComment(Json::String("// b"), Json::commentBefore);
  v.setComment(Json::String("/* s */"), Json::commentAfterOnSameLine);
  v.setComment(Json::String("// a"), Json::commentAfter);
  v.clearComments(true);
  const Json::CommentPlacement placements[] = {
      Json::commentBefore, Json::commentAfterOnSameLine, Json::commentAfter};
  for (Json::CommentPlacement p : placements) {
    JSONTEST_ASSERT(!v.hasComment(p)) << "placement " << int(p);
    JSONTEST_ASSERT(v.getComment(p).empty()) << "placement " << int(p);
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r6_clears_own_on_every_type) {
  Json::Value filledArray(Json::arrayValue);
  filledArray.append(1);
  Json::Value filledObject(Json::objectValue);
  filledObject["k"] = 1;
  const Json::Value values[] = {
      filledArray,  Json::Value(Json::arrayValue),
      filledObject, Json::Value(Json::objectValue),
      Json::Value("s"),
  };
  const bool modes[] = {false, true};
  for (const Json::Value& value : values) {
    for (bool recursive : modes) {
      Json::Value v = value;
      v.setComment(Json::String("// b"), Json::commentBefore);
      v.setComment(Json::String("/* s */"), Json::commentAfterOnSameLine);
      v.setComment(Json::String("// a"), Json::commentAfter);
      v.clearComments(recursive);
      JSONTEST_ASSERT(!hasOwnComment(v))
          << value.toStyledString() << " recursive " << recursive;
    }
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest,
                       test_r7_non_recursive_keeps_descendants) {
  Json::Value tree = makeTree();
  tree.clearComments(false);
  const Json::Value& t = tree;
  struct Case {
    const Json::Value* node;
    Json::CommentPlacement placement;
    const char* expected;
  };
  const Case cases[] = {
      {&t["a"], Json::commentAfterOnSameLine, "// a same line"},
      {&t["a"][0], Json::commentBefore, "// a0 before"},
      {&t["a"][0], Json::commentAfter, "/* a0 after */"},
      {&t["a"][1]["deep"], Json::commentAfter, "// deep after"},
      {&t["a"][1]["deep"][0], Json::commentBefore, "// x before"},
      {&t["a"][1]["deep"][0], Json::commentAfterOnSameLine,
       "/* x same line */"},
      {&t["a"][1]["deep"][0], Json::commentAfter, "// x after"},
      {&t["c"], Json::commentAfter, "// c after"},
  };
  for (const Case& c : cases) {
    JSONTEST_ASSERT(c.node->getComment(c.placement) == c.expected)
        << c.expected;
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r7_array_keeps_element_comments) {
  Json::Value arr(Json::arrayValue);
  arr.append(1);
  arr.append(Json::Value(Json::arrayValue));
  arr[1].append("in");
  arr.setComment(Json::String("// arr"), Json::commentBefore);
  arr[0].setComment(Json::String("// first"), Json::commentAfterOnSameLine);
  arr[1].setComment(Json::String("// second"), Json::commentAfter);
  arr[1][0].setComment(Json::String("// inner"), Json::commentBefore);
  arr.clearComments(false);
  const Json::Value& a = arr;
  JSONTEST_ASSERT_STRING_EQUAL("// first",
                               a[0].getComment(Json::commentAfterOnSameLine));
  JSONTEST_ASSERT_STRING_EQUAL("// second", a[1].getComment(Json::commentAfter));
  JSONTEST_ASSERT_STRING_EQUAL("// inner",
                               a[1][0].getComment(Json::commentBefore));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r7_first_child_before_kept) {
  Json::Value arr(Json::arrayValue);
  arr.append(1);
  arr.append(2);
  arr.setComment(Json::String("// arr"), Json::commentBefore);
  arr[0].setComment(Json::String("// first"), Json::commentBefore);
  arr.clearComments(false);
  const Json::Value& a = arr;
  JSONTEST_ASSERT_STRING_EQUAL("// first", a[0].getComment(Json::commentBefore));

  Json::Value obj(Json::objectValue);
  obj["a"] = 1;
  obj["z"] = 2;
  obj.setComment(Json::String("// obj"), Json::commentBefore);
  obj["a"].setComment(Json::String("// first member"), Json::commentBefore);
  obj.clearComments(false);
  const Json::Value& o = obj;
  JSONTEST_ASSERT_STRING_EQUAL("// first member",
                               o["a"].getComment(Json::commentBefore));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r7_keeps_empty_child_comments) {
  Json::Value v = makeEmptyChildren();
  v.clearComments(false);
  const Json::Value& c = v;
  JSONTEST_ASSERT_STRING_EQUAL("// e before",
                               c[0].getComment(Json::commentBefore));
  JSONTEST_ASSERT_STRING_EQUAL("/* e same line */",
                               c[0].getComment(Json::commentAfterOnSameLine));
  JSONTEST_ASSERT_STRING_EQUAL("// o after", c[1].getComment(Json::commentAfter));
  JSONTEST_ASSERT_STRING_EQUAL("// k before",
                               c[2]["k"].getComment(Json::commentBefore));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r7_last_child_same_line_kept) {
  Json::Value arr(Json::arrayValue);
  arr.append(1);
  arr.append(2);
  arr.setComment(Json::String("// arr"), Json::commentAfterOnSameLine);
  arr[1].setComment(Json::String("// last"), Json::commentAfterOnSameLine);
  arr.clearComments(false);
  const Json::Value& a = arr;
  JSONTEST_ASSERT_STRING_EQUAL("// last",
                               a[1].getComment(Json::commentAfterOnSameLine));

  Json::Value obj(Json::objectValue);
  obj["a"] = 1;
  obj["z"] = 2;
  obj.setComment(Json::String("// obj"), Json::commentAfterOnSameLine);
  obj["z"].setComment(Json::String("// last member"),
                      Json::commentAfterOnSameLine);
  obj.clearComments(false);
  const Json::Value& o = obj;
  JSONTEST_ASSERT_STRING_EQUAL("// last member",
                               o["z"].getComment(Json::commentAfterOnSameLine));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r8_recursive_clears_all) {
  Json::Value tree = makeTree();
  tree.clearComments(true);
  JSONTEST_ASSERT(!anyComment(tree));
  const Json::Value& t = tree;
  JSONTEST_ASSERT(!hasOwnComment(t["a"][1]["deep"][0]));
  JSONTEST_ASSERT(!hasOwnComment(t["c"]));

  Json::Value nest(Json::arrayValue);
  nest[0] = Json::Value(Json::objectValue);
  nest[0]["k"] = Json::Value(Json::arrayValue);
  nest[0]["k"][0] = Json::Value(Json::objectValue);
  nest[0]["k"][0]["leaf"] = 7;
  nest[0]["k"][0]["leaf"].setComment(Json::String("// leaf"),
                                     Json::commentBefore);
  nest.clearComments(true);
  JSONTEST_ASSERT(!anyComment(nest));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r8_clears_deep_nesting) {
  Json::Value chain = makeChain(1200);
  chain.clearComments(true);
  JSONTEST_ASSERT(!anyComment(chain));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r8_clears_empty_child_containers) {
  Json::Value v = makeEmptyChildren();
  v.clearComments(true);
  JSONTEST_ASSERT(!anyComment(v));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r8_clears_member_name_with_nul) {
  Json::Value obj(Json::objectValue);
  const Json::String name("a\0b", 3);
  obj[name] = 1;
  obj[name].setComment(Json::String("// nul"), Json::commentBefore);
  obj.clearComments(true);
  const Json::Value& o = obj;
  JSONTEST_ASSERT(!hasOwnComment(o[name]));
  JSONTEST_ASSERT(!anyComment(obj));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r9_counts_empty_child_containers) {
  Json::Value v = makeEmptyChildren();
  JSONTEST_ASSERT_EQUAL(5u, v.clearComments(true));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r9_returns_number_removed) {
  struct Case {
    const char* name;
    Json::Value value;
    bool recursive;
    std::size_t expected;
  };
  Json::Value childrenOnly(Json::arrayValue);
  childrenOnly.append(1);
  childrenOnly.append(2);
  childrenOnly[0].setComment(Json::String("// one"), Json::commentBefore);
  childrenOnly[1].setComment(Json::String("// two"), Json::commentAfter);
  Json::Value allThree("s");
  allThree.setComment(Json::String("// b"), Json::commentBefore);
  allThree.setComment(Json::String("/* s */"), Json::commentAfterOnSameLine);
  allThree.setComment(Json::String("// a"), Json::commentAfter);
  const Case cases[] = {
      {"tree, not recursive", makeTree(), false, 1},
      {"tree, recursive", makeTree(), true, 9},
      {"children only, not recursive", childrenOnly, false, 0},
      {"children only, recursive", childrenOnly, true, 2},
      {"scalar with three comments", allThree, false, 3},
      {"no comments", Json::Value(Json::objectValue), true, 0},
  };
  for (const Case& c : cases) {
    Json::Value v = c.value;
    JSONTEST_ASSERT(v.clearComments(c.recursive) == c.expected) << c.name;
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r9_second_call_returns_zero) {
  Json::Value tree = makeTree();
  tree.clearComments(true);
  JSONTEST_ASSERT_EQUAL(0u, tree.clearComments(true));

  Json::Value other = makeTree();
  other.clearComments(false);
  JSONTEST_ASSERT_EQUAL(0u, other.clearComments(false));
  JSONTEST_ASSERT_EQUAL(8u, other.clearComments(true));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r9_returns_more_than_255) {
  Json::Value arr(Json::arrayValue);
  for (Json::ArrayIndex i = 0; i < 300; ++i) {
    arr.append(Json::Value(i));
    arr[i].setComment(Json::String("// item"), Json::commentBefore);
  }
  arr.setComment(Json::String("// arr"), Json::commentAfter);
  JSONTEST_ASSERT_EQUAL(301u, arr.clearComments(true));
  JSONTEST_ASSERT(!anyComment(arr));
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r10_scalars_ignore_recursive) {
  const Json::Value scalars[] = {
      Json::Value(),     Json::Value(-5), Json::Value(7u),   Json::Value(2.5),
      Json::Value("txt"), Json::Value(""), Json::Value(true), Json::Value(false),
  };
  for (const Json::Value& s : scalars) {
    Json::Value v = s;
    v.setComment(Json::String("// before"), Json::commentBefore);
    v.setComment(Json::String("// after"), Json::commentAfter);
    JSONTEST_ASSERT(v.countComments(false) == 2u) << s.toStyledString();
    JSONTEST_ASSERT(v.countComments(true) == 2u) << s.toStyledString();
    JSONTEST_ASSERT(v.clearComments(true) == 2u) << s.toStyledString();
    JSONTEST_ASSERT(!hasOwnComment(v)) << s.toStyledString();
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r10_empty_containers) {
  const Json::ValueType types[] = {Json::arrayValue, Json::objectValue};
  for (Json::ValueType t : types) {
    Json::Value v(t);
    v.setComment(Json::String("// own"), Json::commentAfterOnSameLine);
    JSONTEST_ASSERT(v.countComments(false) == 1u) << int(t);
    JSONTEST_ASSERT(v.countComments(true) == 1u) << int(t);
    JSONTEST_ASSERT(v.clearComments(true) == 1u) << int(t);
    JSONTEST_ASSERT(!hasOwnComment(v)) << int(t);
  }
  // Recursive and non-recursive clears leave the same value behind.
  const bool modes[] = {false, true};
  for (Json::ValueType t : types) {
    for (bool recursive : modes) {
      Json::Value v(t);
      v.setComment(Json::String("// own"), Json::commentBefore);
      JSONTEST_ASSERT(v.clearComments(recursive) == 1u)
          << int(t) << " recursive " << recursive;
      JSONTEST_ASSERT(v.countComments(true) == 0u)
          << int(t) << " recursive " << recursive;
    }
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r11_payload_unchanged) {
  const bool modes[] = {false, true};
  for (bool recursive : modes) {
    Json::Value tree = makeTree();
    const Json::Value before = tree;
    tree.clearComments(recursive);
    const Json::Value& t = tree;
    JSONTEST_ASSERT(t == before) << "recursive " << recursive;
    JSONTEST_ASSERT(t.type() == Json::objectValue) << "recursive " << recursive;
    JSONTEST_ASSERT(t.getMemberNames() == before.getMemberNames())
        << "recursive " << recursive;
    JSONTEST_ASSERT(t["a"].size() == 2u) << "recursive " << recursive;
    JSONTEST_ASSERT(t["a"][0].asInt() == 1) << "recursive " << recursive;
    JSONTEST_ASSERT(t["a"][1]["deep"][0].asString() == "x")
        << "recursive " << recursive;
    JSONTEST_ASSERT(t["b"].asString() == "s") << "recursive " << recursive;
    JSONTEST_ASSERT(t["c"].isNull()) << "recursive " << recursive;
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r11_empty_containers_keep_type) {
  const Json::ValueType types[] = {Json::arrayValue, Json::objectValue};
  const bool modes[] = {false, true};
  for (bool recursive : modes) {
    for (Json::ValueType t : types) {
      Json::Value v(t);
      v.setComment(Json::String("// own"), Json::commentBefore);
      const Json::Value before = v;
      v.clearComments(recursive);
      JSONTEST_ASSERT(v.type() == t) << int(t) << " recursive " << recursive;
      JSONTEST_ASSERT(v == before) << int(t) << " recursive " << recursive;
    }
    Json::Value holder(Json::objectValue);
    holder["e"] = Json::Value(Json::arrayValue);
    holder["e"].setComment(Json::String("// e"), Json::commentAfter);
    holder["o"] = Json::Value(Json::objectValue);
    const Json::Value before = holder;
    holder.clearComments(recursive);
    const Json::Value& h = holder;
    JSONTEST_ASSERT(h["e"].isArray()) << "recursive " << recursive;
    JSONTEST_ASSERT(h["o"].isObject()) << "recursive " << recursive;
    JSONTEST_ASSERT(h == before) << "recursive " << recursive;
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r11_offsets_unchanged) {
  const bool modes[] = {false, true};
  for (bool recursive : modes) {
    Json::Value tree = makeTree();
    tree.setOffsetStart(3);
    tree.setOffsetLimit(40);
    tree["a"][0].setOffsetStart(10);
    tree["a"][0].setOffsetLimit(11);
    tree["a"].setOffsetStart(8);
    tree["a"].setOffsetLimit(30);
    tree["b"].setOffsetStart(32);
    tree["b"].setOffsetLimit(35);
    tree.clearComments(recursive);
    const Json::Value& t = tree;
    JSONTEST_ASSERT(t.getOffsetStart() == 3) << "recursive " << recursive;
    JSONTEST_ASSERT(t.getOffsetLimit() == 40) << "recursive " << recursive;
    JSONTEST_ASSERT(t["a"].getOffsetStart() == 8) << "recursive " << recursive;
    JSONTEST_ASSERT(t["a"].getOffsetLimit() == 30) << "recursive " << recursive;
    JSONTEST_ASSERT(t["b"].getOffsetStart() == 32) << "recursive " << recursive;
    JSONTEST_ASSERT(t["b"].getOffsetLimit() == 35) << "recursive " << recursive;
    JSONTEST_ASSERT(t["a"][0].getOffsetStart() == 10)
        << "recursive " << recursive;
    JSONTEST_ASSERT(t["a"][0].getOffsetLimit() == 11)
        << "recursive " << recursive;
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r11_null_and_empty_keep_offsets) {
  const Json::ValueType types[] = {Json::nullValue, Json::arrayValue,
                                   Json::objectValue};
  const bool modes[] = {false, true};
  for (bool recursive : modes) {
    for (Json::ValueType t : types) {
      Json::Value v(t);
      v.setComment(Json::String("// own"), Json::commentBefore);
      v.setOffsetStart(5);
      v.setOffsetLimit(9);
      v.clearComments(recursive);
      JSONTEST_ASSERT(v.getOffsetStart() == 5)
          << int(t) << " recursive " << recursive;
      JSONTEST_ASSERT(v.getOffsetLimit() == 9)
          << int(t) << " recursive " << recursive;
    }
    // The same values as elements of an array.
    Json::Value holder(Json::arrayValue);
    for (int i = 0; i < 3; ++i) {
      Json::Value& e = holder.append(Json::Value(types[i]));
      e.setComment(Json::String("// own"), Json::commentAfter);
      e.setOffsetStart(10 + i);
      e.setOffsetLimit(20 + i);
    }
    holder.clearComments(recursive);
    const Json::Value& h = holder;
    for (int i = 0; i < 3; ++i) {
      JSONTEST_ASSERT(h[i].getOffsetStart() == 10 + i)
          << int(types[i]) << " recursive " << recursive;
      JSONTEST_ASSERT(h[i].getOffsetLimit() == 20 + i)
          << int(types[i]) << " recursive " << recursive;
    }
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r12_written_like_uncommented) {
  const char* const docs[] = {
      "// head\n{\n  \"a\" : 1, // one\n  /* before b */\n"
      "  \"b\" : [ 1, /* two */ 2, 3 ] // arr\n} // tail\n",
      "[ // first\n  true,\n  { \"k\" : null /* k */ },\n  null // last\n]\n",
      "/* only */ 42 // after\n",
  };
  Json::StreamWriterBuilder wb;
  for (const char* doc : docs) {
    const char* end = doc + std::strlen(doc);
    Json::CharReaderBuilder withComments;
    withComments.settings_["collectComments"] = true;
    Json::CharReaderBuilder withoutComments;
    withoutComments.settings_["collectComments"] = false;
    std::unique_ptr<Json::CharReader> r1(withComments.newCharReader());
    std::unique_ptr<Json::CharReader> r2(withoutComments.newCharReader());
    Json::Value commented;
    Json::Value plain;
    Json::String errs;
    JSONTEST_ASSERT(r1->parse(doc, end, &commented, &errs)) << doc << errs;
    JSONTEST_ASSERT(r2->parse(doc, end, &plain, &errs)) << doc << errs;
    const Json::String expected = Json::writeString(wb, plain);
    // The document's comments do show up before they are cleared.
    JSONTEST_ASSERT(Json::writeString(wb, commented) != expected) << doc;
    commented.clearComments(true);
    JSONTEST_ASSERT_STRING_EQUAL(expected, Json::writeString(wb, commented))
        << doc;
  }
}

JSONTEST_FIXTURE_LOCAL(ClearCommentsTest, test_r12_written_like_comment_free) {
  // makeTree() puts commentAfter on nested values, which the reader never
  // does, so this covers placements a parsed document cannot.
  Json::StreamWriterBuilder wb;
  Json::Value plain = makeTree();
  stripByHand(plain);
  const Json::String expected = Json::writeString(wb, plain);
  Json::Value tree = makeTree();
  JSONTEST_ASSERT(Json::writeString(wb, tree) != expected);
  tree.clearComments(true);
  JSONTEST_ASSERT_STRING_EQUAL(expected, Json::writeString(wb, tree));
}
