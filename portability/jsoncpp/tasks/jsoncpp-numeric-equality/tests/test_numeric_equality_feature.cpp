// Tests for comparing numeric Values by value across intValue, uintValue and
// realValue. Included at the end of main.cpp.

#include <set>

struct NumericEqualityTest : JsonTest::TestCase {
  Json::Value parseNumericEqualityDoc(const char* text) {
    Json::CharReaderBuilder builder;
    Json::Value root;
    Json::String errs;
    std::istringstream in(text);
    const bool ok = Json::parseFromStream(builder, in, &root, &errs);
    JSONTEST_ASSERT(ok) << text << ": " << errs;
    return root;
  }
};

namespace {
struct NumericEqualityCase {
  const char* label;
  Json::Value a;
  Json::Value b;
  bool equal;
};

struct NumericPairCase {
  const char* label;
  Json::Value x;
  Json::Value y;
};

struct NumericCompareCase {
  const char* label;
  Json::Value a;
  Json::Value b;
  int expected;
};

struct NumericDocCase {
  const char* left;
  const char* right;
  bool equal;
};

struct NumericDocOrderCase {
  const char* smaller;
  const char* larger;
};

const double kNumericNaN = std::numeric_limits<double>::quiet_NaN();
const double kNumericInf = std::numeric_limits<double>::infinity();
} // namespace

JSONTEST_FIXTURE_LOCAL(NumericEqualityTest, test_r1_equality_by_value) {
  const NumericEqualityCase cases[] = {
      {"1 vs 1u", Json::Value(1), Json::Value(1u), true},
      {"1u vs 1.0", Json::Value(1u), Json::Value(1.0), true},
      {"1 vs 1.0", Json::Value(1), Json::Value(1.0), true},
      {"-5 vs -5.0", Json::Value(-5), Json::Value(-5.0), true},
      {"0 vs -0.0", Json::Value(0), Json::Value(-0.0), true},
      {"0u vs -0.0", Json::Value(0u), Json::Value(-0.0), true},
      {"0.0 vs -0.0", Json::Value(0.0), Json::Value(-0.0), true},
      {"Int64 max vs UInt64 2^63-1", Json::Value(Json::Value::maxInt64),
       Json::Value(Json::UInt64(9223372036854775807ULL)), true},
      {"Int64 max vs UInt64 2^63", Json::Value(Json::Value::maxInt64),
       Json::Value(Json::UInt64(9223372036854775808ULL)), false},
      {"Int64 min vs Int64 min+1", Json::Value(Json::Value::minInt64),
       Json::Value(Json::Int64(-9223372036854775807LL)), false},
      {"Int64 -2^53-1 vs -2^53 double",
       Json::Value(Json::Int64(-9007199254740993LL)),
       Json::Value(-9007199254740992.0), false},
      {"UInt64 2^53+1 vs 2^53 double",
       Json::Value(Json::UInt64(9007199254740993ULL)),
       Json::Value(9007199254740992.0), false},
      {"UInt64 2^63+1 vs 2^63 double",
       Json::Value(Json::UInt64(9223372036854775809ULL)),
       Json::Value(9223372036854775808.0), false},
      {"UInt64 2^63 vs 2^63 double",
       Json::Value(Json::UInt64(9223372036854775808ULL)),
       Json::Value(9223372036854775808.0), true},
      {"Int64 min vs -2^63 double", Json::Value(Json::Value::minInt64),
       Json::Value(-9223372036854775808.0), true},
      {"Int64 2^53+1 vs 2^53 double",
       Json::Value(Json::Int64(9007199254740993LL)),
       Json::Value(9007199254740992.0), false},
      {"Int64 max vs 2^63 double", Json::Value(Json::Value::maxInt64),
       Json::Value(9223372036854775808.0), false},
      {"UInt64 max vs 2^64 double", Json::Value(Json::Value::maxUInt64),
       Json::Value(18446744073709551616.0), false},
      {"Int64 2^60+1 vs 2^60 double",
       Json::Value(Json::Int64(1152921504606846977LL)),
       Json::Value(1152921504606846976.0), false},
      {"UInt64 2^54+1 vs 2^54 double",
       Json::Value(Json::UInt64(18014398509481985ULL)),
       Json::Value(18014398509481984.0), false},
      {"Int64 min+1 vs -2^63 double",
       Json::Value(Json::Int64(-9223372036854775807LL)),
       Json::Value(-9223372036854775808.0), false},
      {"0.0 vs smallest subnormal", Json::Value(0.0),
       Json::Value(std::numeric_limits<double>::denorm_min()), false},
      {"1e-310 vs 2e-310", Json::Value(1e-310), Json::Value(2e-310), false},
      {"Int64 -1 vs UInt64 max", Json::Value(Json::Int64(-1)),
       Json::Value(Json::Value::maxUInt64), false},
      {"2 vs 2.5", Json::Value(2), Json::Value(2.5), false},
      {"-3 vs -3.5", Json::Value(-3), Json::Value(-3.5), false},
      {"1 vs 1.0000000001", Json::Value(1), Json::Value(1.0000000001), false},
      {"Int64 2^32 vs 0u", Json::Value(Json::Int64(4294967296LL)),
       Json::Value(0u), false},
      {"UInt64 2^32+1 vs 1", Json::Value(Json::UInt64(4294967297ULL)),
       Json::Value(1), false},
      {"1.0 vs 1.0+2^-52", Json::Value(1.0),
       Json::Value(1.0 + std::numeric_limits<double>::epsilon()), false},
      {"inf vs -inf", Json::Value(kNumericInf), Json::Value(-kNumericInf),
       false},
      {"1 vs true", Json::Value(1), Json::Value(true), false},
      {"0 vs null", Json::Value(0), Json::Value(), false},
      {"0.0 vs false", Json::Value(0.0), Json::Value(false), false},
      {"1 vs \"1\"", Json::Value(1), Json::Value("1"), false},
  };
  for (const auto& c : cases) {
    JSONTEST_ASSERT((c.a == c.b) == c.equal) << c.label << ": a == b";
    JSONTEST_ASSERT((c.b == c.a) == c.equal) << c.label << ": b == a";
    JSONTEST_ASSERT((c.a != c.b) == !c.equal) << c.label << ": a != b";
    JSONTEST_ASSERT((c.b != c.a) == !c.equal) << c.label << ": b != a";
  }
}

JSONTEST_FIXTURE_LOCAL(NumericEqualityTest, test_r2_orders_by_value) {
  // In each pair x is smaller than y.
  const NumericPairCase cases[] = {
      {"-1 < 0u", Json::Value(-1), Json::Value(0u)},
      {"1u < 2", Json::Value(1u), Json::Value(2)},
      {"1.5 < 2u", Json::Value(1.5), Json::Value(2u)},
      {"2.5 < 3", Json::Value(2.5), Json::Value(3)},
      {"-0.5 < 0", Json::Value(-0.5), Json::Value(0)},
      {"-3.5 < -3", Json::Value(-3.5), Json::Value(-3)},
      {"3 < 3.5", Json::Value(3), Json::Value(3.5)},
      {"Int64 -1 < UInt64 max", Json::Value(Json::Int64(-1)),
       Json::Value(Json::Value::maxUInt64)},
      {"Int64 min < 0u", Json::Value(Json::Value::minInt64), Json::Value(0u)},
      {"-2 < -1", Json::Value(-2), Json::Value(-1)},
      {"1 < UInt64 2^63", Json::Value(1),
       Json::Value(Json::UInt64(9223372036854775808ULL))},
      {"0u < UInt64 max", Json::Value(0u), Json::Value(Json::Value::maxUInt64)},
      {"Int64 max < UInt64 2^63", Json::Value(Json::Value::maxInt64),
       Json::Value(Json::UInt64(9223372036854775808ULL))},
      {"2^53 double < Int64 2^53+1", Json::Value(9007199254740992.0),
       Json::Value(Json::Int64(9007199254740993LL))},
      {"Int64 -2^53-1 < -2^53 double",
       Json::Value(Json::Int64(-9007199254740993LL)),
       Json::Value(-9007199254740992.0)},
      {"2^53 double < UInt64 2^53+1", Json::Value(9007199254740992.0),
       Json::Value(Json::UInt64(9007199254740993ULL))},
      {"UInt64 2^53+1 < 2^53+2 double",
       Json::Value(Json::UInt64(9007199254740993ULL)),
       Json::Value(9007199254740994.0)},
      {"Int64 max < 2^63 double", Json::Value(Json::Value::maxInt64),
       Json::Value(9223372036854775808.0)},
      {"UInt64 max < 2^64 double", Json::Value(Json::Value::maxUInt64),
       Json::Value(18446744073709551616.0)},
      {"-2^63-2048 double < Int64 min", Json::Value(-9223372036854777856.0),
       Json::Value(Json::Value::minInt64)},
      {"-inf < Int64 min", Json::Value(-kNumericInf),
       Json::Value(Json::Value::minInt64)},
      {"UInt64 max < inf", Json::Value(Json::Value::maxUInt64),
       Json::Value(kNumericInf)},
      {"-inf < 0u", Json::Value(-kNumericInf), Json::Value(0u)},
      {"max double < inf",
       Json::Value(std::numeric_limits<double>::max()),
       Json::Value(kNumericInf)},
      {"-inf < lowest double", Json::Value(-kNumericInf),
       Json::Value(std::numeric_limits<double>::lowest())},
      {"null < -inf", Json::Value(), Json::Value(-kNumericInf)},
      {"1e300 < \"\"", Json::Value(1e300), Json::Value("")},
      {"2 < true", Json::Value(2), Json::Value(true)},
  };
  for (const auto& c : cases) {
    const Json::Value& x = c.x;
    const Json::Value& y = c.y;
    JSONTEST_ASSERT(x < y) << c.label << ": x < y";
    JSONTEST_ASSERT(!(y < x)) << c.label << ": !(y < x)";
    JSONTEST_ASSERT(y > x) << c.label << ": y > x";
    JSONTEST_ASSERT(!(x > y)) << c.label << ": !(x > y)";
    JSONTEST_ASSERT(x <= y) << c.label << ": x <= y";
    JSONTEST_ASSERT(!(y <= x)) << c.label << ": !(y <= x)";
    JSONTEST_ASSERT(y >= x) << c.label << ": y >= x";
    JSONTEST_ASSERT(!(x >= y)) << c.label << ": !(x >= y)";
  }
}

JSONTEST_FIXTURE_LOCAL(NumericEqualityTest,
                       test_r2_equal_numbers_neither_less_nor_greater) {
  // Each pair holds the same number in two types.
  const NumericPairCase cases[] = {
      {"1 vs 1u", Json::Value(1), Json::Value(1u)},
      {"1u vs 1.0", Json::Value(1u), Json::Value(1.0)},
      {"0 vs -0.0", Json::Value(0), Json::Value(-0.0)},
      {"Int64 max vs UInt64 2^63-1", Json::Value(Json::Value::maxInt64),
       Json::Value(Json::UInt64(9223372036854775807ULL))},
      {"UInt64 2^63 vs 2^63 double",
       Json::Value(Json::UInt64(9223372036854775808ULL)),
       Json::Value(9223372036854775808.0)},
  };
  for (const auto& c : cases) {
    const Json::Value& a = c.x;
    const Json::Value& b = c.y;
    JSONTEST_ASSERT(!(a < b)) << c.label << ": !(a < b)";
    JSONTEST_ASSERT(!(b < a)) << c.label << ": !(b < a)";
    JSONTEST_ASSERT(!(a > b)) << c.label << ": !(a > b)";
    JSONTEST_ASSERT(!(b > a)) << c.label << ": !(b > a)";
    JSONTEST_ASSERT(a <= b) << c.label << ": a <= b";
    JSONTEST_ASSERT(b <= a) << c.label << ": b <= a";
    JSONTEST_ASSERT(a >= b) << c.label << ": a >= b";
    JSONTEST_ASSERT(b >= a) << c.label << ": b >= a";
  }

  std::set<Json::Value> keys;
  keys.insert(Json::Value(1));
  keys.insert(Json::Value(1u));
  keys.insert(Json::Value(1.0));
  keys.insert(Json::Value(2));
  keys.insert(Json::Value(2.0));
  JSONTEST_ASSERT_EQUAL(2u, keys.size());
}

JSONTEST_FIXTURE_LOCAL(NumericEqualityTest, test_r2_le_ge_negate_less_than) {
  // a <= b is !(b < a) and a >= b is !(a < b), so with a NaN on either side,
  // where < is false both ways, <= and >= are true.
  const Json::Value nan(kNumericNaN);
  const Json::Value numbers[] = {
      Json::Value(kNumericNaN), Json::Value(0),
      Json::Value(0u),          Json::Value(-1),
      Json::Value(1.5),         Json::Value(Json::Value::maxUInt64),
  };
  for (const auto& x : numbers) {
    const Json::String label = x.asString();
    JSONTEST_ASSERT(nan <= x) << "NaN <= " << label;
    JSONTEST_ASSERT(x <= nan) << label << " <= NaN";
    JSONTEST_ASSERT(nan >= x) << "NaN >= " << label;
    JSONTEST_ASSERT(x >= nan) << label << " >= NaN";
  }
}

JSONTEST_FIXTURE_LOCAL(NumericEqualityTest, test_r3_compare_by_value) {
  const NumericCompareCase cases[] = {
      {"1 vs 1.0", Json::Value(1), Json::Value(1.0), 0},
      {"1u vs 1", Json::Value(1u), Json::Value(1), 0},
      {"-0.0 vs 0u", Json::Value(-0.0), Json::Value(0u), 0},
      {"UInt64 2^63 vs 2^63 double",
       Json::Value(Json::UInt64(9223372036854775808ULL)),
       Json::Value(9223372036854775808.0), 0},
      {"1.5 vs 2u", Json::Value(1.5), Json::Value(2u), -1},
      {"2u vs 1.5", Json::Value(2u), Json::Value(1.5), 1},
      {"2 vs 1u", Json::Value(2), Json::Value(1u), 1},
      {"Int64 -1 vs UInt64 max", Json::Value(Json::Int64(-1)),
       Json::Value(Json::Value::maxUInt64), -1},
      {"UInt64 max vs Int64 -1", Json::Value(Json::Value::maxUInt64),
       Json::Value(Json::Int64(-1)), 1},
      {"Int64 2^53+1 vs 2^53 double",
       Json::Value(Json::Int64(9007199254740993LL)),
       Json::Value(9007199254740992.0), 1},
      {"2^63 double vs Int64 max", Json::Value(9223372036854775808.0),
       Json::Value(Json::Value::maxInt64), 1},
      {"Int64 2^53+1 vs Int64 2^53",
       Json::Value(Json::Int64(9007199254740993LL)),
       Json::Value(Json::Int64(9007199254740992LL)), 1},
      {"UInt64 2^53 vs UInt64 2^53+1",
       Json::Value(Json::UInt64(9007199254740992ULL)),
       Json::Value(Json::UInt64(9007199254740993ULL)), -1},
      {"5 vs 2", Json::Value(5), Json::Value(2), 1},
      {"Int64 2^32 vs 0", Json::Value(Json::Int64(4294967296LL)),
       Json::Value(0), 1},
      {"1.5 vs 2.0", Json::Value(1.5), Json::Value(2.0), -1},
      {"0.0 vs 10.0", Json::Value(0.0), Json::Value(10.0), -1},
      {"3 vs true", Json::Value(3), Json::Value(true), -1},
      {"1 vs null", Json::Value(1), Json::Value(), 1},
      {"null vs 1.5", Json::Value(), Json::Value(1.5), -1},
  };
  for (const auto& c : cases) {
    JSONTEST_ASSERT(c.a.compare(c.b) == c.expected)
        << c.label << ": got " << c.a.compare(c.b);
  }
}

JSONTEST_FIXTURE_LOCAL(NumericEqualityTest,
                       test_r4_parsed_documents_equal_by_value) {
  const NumericDocCase cases[] = {
      {R"({"a": 1, "b": [0, 3, -2], "c": {"d": 4}})",
       R"({"a": 1.0, "b": [-0.0, 3e0, -2.0], "c": {"d": 4.0}})", true},
      {"[[7]]", "[[7.0]]", true},
      {"[9223372036854775808]", "[9223372036854775808.0]", true},
      {"[9007199254740993]", "[9007199254740993.0]", false},
      {"[18446744073709551615]", "[18446744073709551616]", false},
      {R"({"a": 1})", R"({"a": true})", false},
      {R"({"a": 1})", R"({"a": "1"})", false},
      {R"({"a": 1})", R"({"b": 1.0})", false},
      {"[1, 2]", "[1.0]", false},
  };
  for (const auto& c : cases) {
    const Json::Value left = parseNumericEqualityDoc(c.left);
    const Json::Value right = parseNumericEqualityDoc(c.right);
    JSONTEST_ASSERT((left == right) == c.equal)
        << c.left << " == " << c.right;
    JSONTEST_ASSERT((right == left) == c.equal)
        << c.right << " == " << c.left;
    JSONTEST_ASSERT((left != right) == !c.equal)
        << c.left << " != " << c.right;
  }

  Json::Value built;
  built["a"] = 1u;
  built["b"].append(0u);
  built["b"].append(3.0);
  built["b"].append(Json::Int64(-2));
  built["c"]["d"] = Json::UInt64(4);
  const Json::Value parsed =
      parseNumericEqualityDoc(R"({"a": 1, "b": [0, 3, -2], "c": {"d": 4}})");
  JSONTEST_ASSERT(parsed == built);
  JSONTEST_ASSERT(built == parsed);
  JSONTEST_ASSERT(parsed.compare(built) == 0);

  // Entries are compared with ==, so a NaN entry makes two containers unequal
  // even though neither is less than the other.
  Json::Value nanArray(Json::arrayValue);
  nanArray.append(kNumericNaN);
  const Json::Value otherNanArray = nanArray;
  Json::Value oneArray(Json::arrayValue);
  oneArray.append(1);
  Json::Value nanObject;
  nanObject["a"] = kNumericNaN;
  Json::Value oneObject;
  oneObject["a"] = 1.0;
  JSONTEST_ASSERT(!(nanArray == oneArray));
  JSONTEST_ASSERT(!(oneArray == nanArray));
  JSONTEST_ASSERT(!(nanArray == otherNanArray));
  JSONTEST_ASSERT(!(nanObject == oneObject));
  JSONTEST_ASSERT(!(oneObject == nanObject));

  // Not even to itself, compared through the same object.
  const Json::Value& sameNanArray = nanArray;
  const Json::Value& sameNanObject = nanObject;
  JSONTEST_ASSERT(!(nanArray == sameNanArray));
  JSONTEST_ASSERT(nanArray != sameNanArray);
  JSONTEST_ASSERT(!(nanObject == sameNanObject));
  JSONTEST_ASSERT(nanObject != sameNanObject);
}

JSONTEST_FIXTURE_LOCAL(NumericEqualityTest,
                       test_r4_parsed_documents_ordered_by_value) {
  const NumericDocOrderCase cases[] = {
      {"[1.5]", "[2]"},
      {R"({"k": 1.5})", R"({"k": 2})"},
      {"[2.0, 0.5]", "[2, 1]"},
      {"[1, 5.0]", "[2.0, 0]"},
      {R"({"a": 1, "b": 5.0})", R"({"a": 2.0, "b": 0})"},
      {"[[3.5]]", "[[4]]"},
      {"[5.0]", "[1, 1]"},
      {"[5.0]", "[1, 1, 1]"},
      {R"({"z": 9})", R"({"a": 1, "b": 2, "c": 3.0})"},
      {R"({"a": 1, "c": 0})", R"({"a": 2.0, "b": 1})"},
  };
  for (const auto& c : cases) {
    const Json::Value x = parseNumericEqualityDoc(c.smaller);
    const Json::Value y = parseNumericEqualityDoc(c.larger);
    JSONTEST_ASSERT(x < y) << c.smaller << " < " << c.larger;
    JSONTEST_ASSERT(!(y < x)) << "!(" << c.larger << " < " << c.smaller << ")";
    JSONTEST_ASSERT(y > x) << c.larger << " > " << c.smaller;
    JSONTEST_ASSERT(x.compare(y) == -1) << c.smaller << " compare " << c.larger;
    JSONTEST_ASSERT(y.compare(x) == 1) << c.larger << " compare " << c.smaller;
  }
}

JSONTEST_FIXTURE_LOCAL(NumericEqualityTest, test_r5_nan_is_unordered) {
  const Json::Value nan(kNumericNaN);
  const Json::Value numbers[] = {
      Json::Value(kNumericNaN),           Json::Value(0),
      Json::Value(0u),                    Json::Value(0.0),
      Json::Value(-1),                    Json::Value(Json::Value::maxUInt64),
      Json::Value(Json::Value::minInt64), Json::Value(kNumericInf),
      Json::Value(-kNumericInf),
  };
  for (const auto& x : numbers) {
    const Json::String label = x.asString();
    JSONTEST_ASSERT(!(nan == x)) << "NaN == " << label;
    JSONTEST_ASSERT(!(x == nan)) << label << " == NaN";
    JSONTEST_ASSERT(nan != x) << "NaN != " << label;
    JSONTEST_ASSERT(x != nan) << label << " != NaN";
    JSONTEST_ASSERT(!(nan < x)) << "NaN < " << label;
    JSONTEST_ASSERT(!(x < nan)) << label << " < NaN";
    JSONTEST_ASSERT(!(nan > x)) << "NaN > " << label;
    JSONTEST_ASSERT(!(x > nan)) << label << " > NaN";
  }

  // A NaN is not equal to itself either, compared through the same object.
  const Json::Value& self = nan;
  JSONTEST_ASSERT(!(nan == self));
  JSONTEST_ASSERT(nan != self);
  JSONTEST_ASSERT(!(nan < self));
  JSONTEST_ASSERT(!(nan > self));

  // Against non-numbers a NaN keeps its place in the type order.
  JSONTEST_ASSERT(!(nan == Json::Value()));
  JSONTEST_ASSERT(!(nan == Json::Value(false)));
  JSONTEST_ASSERT(Json::Value() < nan);
  JSONTEST_ASSERT(nan < Json::Value(""));
  JSONTEST_ASSERT(nan < Json::Value(false));
}

JSONTEST_FIXTURE_LOCAL(NumericEqualityTest,
                       test_r5_nan_of_any_sign_or_payload) {
  // A negative NaN and a NaN with a payload are NaNs like any other.
  const Json::Value nans[] = {
      Json::Value(std::copysign(kNumericNaN, -1.0)),
      Json::Value(std::nan("1")),
  };
  const Json::Value numbers[] = {
      Json::Value(0),           Json::Value(0u),
      Json::Value(0.0),         Json::Value(-1),
      Json::Value(1.5),         Json::Value(kNumericInf),
      Json::Value(-kNumericInf), Json::Value(kNumericNaN),
  };
  for (const auto& nan : nans) {
    const Json::Value& self = nan;
    JSONTEST_ASSERT(!(nan == self));
    JSONTEST_ASSERT(nan != self);
    for (const auto& x : numbers) {
      const Json::String label = x.asString();
      JSONTEST_ASSERT(!(nan == x)) << "NaN == " << label;
      JSONTEST_ASSERT(!(x == nan)) << label << " == NaN";
      JSONTEST_ASSERT(nan != x) << "NaN != " << label;
      JSONTEST_ASSERT(x != nan) << label << " != NaN";
      JSONTEST_ASSERT(!(nan < x)) << "NaN < " << label;
      JSONTEST_ASSERT(!(x < nan)) << label << " < NaN";
      JSONTEST_ASSERT(!(nan > x)) << "NaN > " << label;
      JSONTEST_ASSERT(!(x > nan)) << label << " > NaN";
    }
  }
}
