// Tests for writing doubles in their shortest round-trip form by default.
// Included at the end of main.cpp.

#include <cstdio>
#include <cstdlib>
#include <iomanip>
#include <limits>

struct ShortestDoublesTest : JsonTest::TestCase {};

namespace {

struct ShortestDoubleCase {
  double value;
  const char* literal;
  const char* expected;
};

Json::String writeWithDefaultBuilder(double value) {
  Json::StreamWriterBuilder builder;
  return Json::writeString(builder, Json::Value(value));
}

// The significant digits of 'value' rounded to the fewest significant digits
// (1 to 17) that read back as the same double, without trailing zeros.
Json::String fewestRoundTripDigits(double value) {
  char buffer[40];
  for (int digits = 1; digits <= 17; ++digits) {
    std::snprintf(buffer, sizeof(buffer), "%.*e", digits - 1, value);
    if (digits == 17 || std::strtod(buffer, nullptr) == value)
      break;
  }
  Json::String result;
  for (const char* c = buffer; *c != 'e'; ++c) {
    if (*c >= '0' && *c <= '9')
      result += *c;
  }
  while (result.size() > 1 && result[result.size() - 1] == '0')
    result.erase(result.size() - 1);
  return result;
}

// The significant digits of a written number: the digits before any exponent,
// without leading and trailing zeros ("0" for zero).
Json::String significantDigitsOf(const Json::String& text) {
  Json::String digits;
  for (char c : text) {
    if (c == 'e' || c == 'E')
      break;
    if ((c >= '1' && c <= '9') || (c == '0' && digits.size() > 0))
      digits += c;
  }
  while (digits.size() > 1 && digits[digits.size() - 1] == '0')
    digits.erase(digits.size() - 1);
  return digits.size() > 0 ? digits : Json::String("0");
}

// 0.1 + 0.2 needs 17 digits, 1e16 has the largest fixed-notation exponent,
// 1e17 the smallest exponent-notation one, denorm_min is subnormal and -0.0
// keeps its sign.
Json::Value edgeCaseReals() {
  Json::Value root(Json::arrayValue);
  root.append(0.1 + 0.2);
  root.append(1e16);
  root.append(1e17);
  root.append(std::numeric_limits<double>::denorm_min());
  root.append(-0.0);
  return root;
}

#if JSON_USE_EXCEPTION
bool writeThrowsLogicError(const Json::StreamWriterBuilder& builder,
                           double value) {
  try {
    Json::writeString(builder, value);
  } catch (const Json::LogicError&) {
    return true;
  } catch (...) {
  }
  return false;
}
#endif

} // namespace

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest, test_r1_shortest_digits) {
  const ShortestDoubleCase cases[] = {
      {0.1, "0.1", "0.1"},
      {0.2, "0.2", "0.2"},
      {0.3, "0.3", "0.3"},
      {0.7, "0.7", "0.7"},
      {1.1, "1.1", "1.1"},
      {3.3, "3.3", "3.3"},
      {-1.1, "-1.1", "-1.1"},
      {0.5, "0.5", "0.5"},
      {123.456, "123.456", "123.456"},
      {1234.56789, "1234.56789", "1234.56789"},
      {1.2345678901234, "1.2345678901234", "1.2345678901234"},
      {2147483647.5, "2147483647.5", "2147483647.5"},
      {0.1 + 0.2, "0.1 + 0.2", "0.30000000000000004"},
      {1.0 / 3, "1.0 / 3", "0.3333333333333333"},
      {2.0 / 3, "2.0 / 3", "0.6666666666666666"},
      {1.0000000000000002, "1.0000000000000002", "1.0000000000000002"},
      {0.9999999999999999, "0.9999999999999999", "0.9999999999999999"},
  };
  for (const auto& c : cases) {
    const Json::String actual = writeWithDefaultBuilder(c.value);
    JSONTEST_ASSERT(actual == c.expected)
        << "value " << c.literal << ": expected " << c.expected << ", got "
        << actual;
  }
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest,
                       test_r1_reads_back_with_fewest_digits) {
  std::vector<double> values;
  for (int i = 1; i <= 100; ++i) {
    values.push_back(i / 10.0);
    values.push_back(i / 1000.0);
    values.push_back(1.0 / i);
    values.push_back(i * 1.1);
    values.push_back(-i / 7.0);
    values.push_back(std::sqrt(static_cast<double>(i)));
  }
  for (int exponent = -1074; exponent <= 1023; exponent += 11)
    values.push_back(std::ldexp(1.0, exponent));
  for (int exponent = -30; exponent <= 30; ++exponent)
    values.push_back(std::pow(10.0, exponent) * 3.7);
  values.push_back(std::numeric_limits<double>::max());
  values.push_back(std::numeric_limits<double>::lowest());
  values.push_back(std::numeric_limits<double>::min());
  values.push_back(std::numeric_limits<double>::denorm_min());
  values.push_back(std::nextafter(1.0, 2.0));
  values.push_back(std::nextafter(1.0, 0.0));

  Json::StreamWriterBuilder writerBuilder;
  Json::CharReaderBuilder readerBuilder;
  std::unique_ptr<Json::CharReader> reader(readerBuilder.newCharReader());
  for (double value : values) {
    const Json::String text = Json::writeString(writerBuilder, value);
    Json::Value parsed;
    Json::String errors;
    const bool ok =
        reader->parse(text.data(), text.data() + text.size(), &parsed, &errors);
    JSONTEST_ASSERT(ok && parsed.isDouble() && parsed.asDouble() == value)
        << "value " << value << " written as " << text
        << " does not read back: " << errors;
    const Json::String expectedDigits = fewestRoundTripDigits(value);
    const Json::String actualDigits = significantDigitsOf(text);
    JSONTEST_ASSERT(actualDigits == expectedDigits)
        << "value " << value << " written as " << text
        << ": significant digits " << actualDigits << ", expected "
        << expectedDigits;
  }
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest, test_r2_notation) {
  const ShortestDoubleCase cases[] = {
      {100.0, "100.0", "100.0"},
      {1.0, "1.0", "1.0"},
      {-3.0, "-3.0", "-3.0"},
      {0.0, "0.0", "0.0"},
      {-0.0, "-0.0", "-0.0"},
      {0.0001, "0.0001", "0.0001"},
      {0.0001234, "0.0001234", "0.0001234"},
      {1e-5, "1e-5", "1e-05"},
      {-2.5e-5, "-2.5e-5", "-2.5e-05"},
      {1e-7, "1e-7", "1e-07"},
      {1.5e-300, "1.5e-300", "1.5e-300"},
      {std::numeric_limits<double>::denorm_min(), "denorm_min", "5e-324"},
      {std::numeric_limits<double>::min(), "min",
       "2.2250738585072014e-308"},
      {1e16, "1e16", "10000000000000000.0"},
      {72057594037927936.0, "2^56", "72057594037927940.0"},
      {9007199254740992.0, "2^53", "9007199254740992.0"},
      {1e17, "1e17", "1e+17"},
      {1.5e17, "1.5e17", "1.5e+17"},
      {123456789012345678.0, "123456789012345678.0",
       "1.2345678901234568e+17"},
      {9223372036854775808.0, "2^63", "9.223372036854776e+18"},
      {1e21, "1e21", "1e+21"},
      {1e23, "1e23", "1e+23"},
      {-1e100, "-1e100", "-1e+100"},
      {1.5e300, "1.5e300", "1.5e+300"},
      {std::numeric_limits<double>::max(), "max",
       "1.7976931348623157e+308"},
  };
  for (const auto& c : cases) {
    const Json::String actual = writeWithDefaultBuilder(c.value);
    JSONTEST_ASSERT(actual == c.expected)
        << "value " << c.literal << ": expected " << c.expected << ", got "
        << actual;
  }
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest, test_r3_as_string) {
  const ShortestDoubleCase cases[] = {
      {0.1, "0.1", "0.1"},
      {1.1, "1.1", "1.1"},
      {1e-5, "1e-5", "1e-05"},
      {100.0, "100.0", "100.0"},
      {72057594037927936.0, "2^56", "72057594037927940.0"},
      {9223372036854775808.0, "2^63", "9.223372036854776e+18"},
      {-0.0, "-0.0", "-0.0"},
  };
  for (const auto& c : cases) {
    const Json::String actual = Json::Value(c.value).asString();
    JSONTEST_ASSERT(actual == c.expected)
        << "value " << c.literal << ": expected " << c.expected << ", got "
        << actual;
  }
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest, test_r3_value_to_string) {
  const ShortestDoubleCase cases[] = {
      {0.1, "0.1", "0.1"},
      {1.1, "1.1", "1.1"},
      {1e-5, "1e-5", "1e-05"},
      {100.0, "100.0", "100.0"},
      {72057594037927936.0, "2^56", "72057594037927940.0"},
      {9223372036854775808.0, "2^63", "9.223372036854776e+18"},
      {-0.0, "-0.0", "-0.0"},
  };
  for (const auto& c : cases) {
    const Json::String actual = Json::valueToString(c.value);
    JSONTEST_ASSERT(actual == c.expected)
        << "value " << c.literal << ": expected " << c.expected << ", got "
        << actual;
  }
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest, test_r3_to_styled_string) {
  JSONTEST_ASSERT_STRING_EQUAL("0.1\n", Json::Value(0.1).toStyledString());
  JSONTEST_ASSERT_STRING_EQUAL("1e-05\n", Json::Value(1e-5).toStyledString());
  JSONTEST_ASSERT_STRING_EQUAL("0.30000000000000004\n",
                               Json::Value(0.1 + 0.2).toStyledString());
  JSONTEST_ASSERT_STRING_EQUAL("10000000000000000.0\n",
                               Json::Value(1e16).toStyledString());
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest, test_r3_stream_operator) {
  Json::OStringStream out;
  out << Json::Value(0.1);
  JSONTEST_ASSERT_STRING_EQUAL("0.1", out.str());
  Json::OStringStream sumOut;
  sumOut << Json::Value(0.1 + 0.2);
  JSONTEST_ASSERT_STRING_EQUAL("0.30000000000000004", sumOut.str());
  Json::OStringStream largeOut;
  largeOut << Json::Value(1e16);
  JSONTEST_ASSERT_STRING_EQUAL("10000000000000000.0", largeOut.str());
  Json::OStringStream precisionOut;
  precisionOut << std::setprecision(3) << Json::Value(1.0 / 3);
  JSONTEST_ASSERT_STRING_EQUAL("0.3333333333333333", precisionOut.str());
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest, test_r4_fast_writer) {
  Json::Value root(Json::arrayValue);
  root.append(0.1);
  root.append(1e-5);
  root.append(100.0);
  Json::FastWriter writer;
  JSONTEST_ASSERT_STRING_EQUAL("[0.1,1e-05,100.0]\n", writer.write(root));
  JSONTEST_ASSERT_STRING_EQUAL(
      "[0.30000000000000004,10000000000000000.0,1e+17,5e-324,-0.0]\n",
      writer.write(edgeCaseReals()));
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest, test_r4_styled_writer) {
  Json::Value root(Json::arrayValue);
  root.append(0.1);
  root.append(1e-5);
  root.append(100.0);
  Json::StyledWriter writer;
  JSONTEST_ASSERT_STRING_EQUAL("[ 0.1, 1e-05, 100.0 ]\n", writer.write(root));
  JSONTEST_ASSERT_STRING_EQUAL(
      "[ 0.30000000000000004, 10000000000000000.0, 1e+17, 5e-324, -0.0 ]\n",
      writer.write(edgeCaseReals()));
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest, test_r4_styled_stream_writer) {
  Json::Value root(Json::arrayValue);
  root.append(0.1);
  root.append(1e-5);
  root.append(100.0);
  Json::StyledStreamWriter writer;
  Json::OStringStream out;
  writer.write(out, root);
  JSONTEST_ASSERT_STRING_EQUAL("[ 0.1, 1e-05, 100.0 ]\n", out.str());
  Json::OStringStream edgeOut;
  writer.write(edgeOut, edgeCaseReals());
  JSONTEST_ASSERT_STRING_EQUAL(
      "[ 0.30000000000000004, 10000000000000000.0, 1e+17, 5e-324, -0.0 ]\n",
      edgeOut.str());
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest, test_r5_defaults_omit_precision) {
  Json::Value settings;
  Json::StreamWriterBuilder::setDefaults(&settings);
  JSONTEST_ASSERT(!settings.isMember("precision"));
  Json::Value expected;
  expected["commentStyle"] = "All";
  expected["indentation"] = "\t";
  expected["enableYAMLCompatibility"] = false;
  expected["dropNullPlaceholders"] = false;
  expected["useSpecialFloats"] = false;
  expected["emitUTF8"] = false;
  expected["precisionType"] = "significant";
  JSONTEST_ASSERT(settings == expected)
      << "defaults: " << settings.toStyledString();
  Json::StreamWriterBuilder builder;
  JSONTEST_ASSERT(!builder.settings_.isMember("precision"));
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest, test_r5_null_precision_is_shortest) {
  Json::StreamWriterBuilder builder;
  builder["precision"] = Json::Value();
  JSONTEST_ASSERT_STRING_EQUAL("1.1", Json::writeString(builder, 1.1));
  JSONTEST_ASSERT_STRING_EQUAL("0.1", Json::writeString(builder, 0.1));
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest,
                       test_r5_precision_type_alone_has_no_effect) {
  Json::StreamWriterBuilder builder;
  builder["precisionType"] = "decimal";
  JSONTEST_ASSERT_STRING_EQUAL("0.1", Json::writeString(builder, 0.1));
  JSONTEST_ASSERT_STRING_EQUAL("1e-05", Json::writeString(builder, 1e-5));
  JSONTEST_ASSERT_STRING_EQUAL("1234.56789",
                               Json::writeString(builder, 1234.56789));
  builder["precisionType"] = "significant";
  JSONTEST_ASSERT_STRING_EQUAL("0.1", Json::writeString(builder, 0.1));
#if JSON_USE_EXCEPTION
  builder["precisionType"] = "invalid";
  JSONTEST_ASSERT_THROWS(Json::writeString(builder, 0.1));
  builder["precisionType"] = "";
  JSONTEST_ASSERT_THROWS(Json::writeString(builder, 0.1));
  builder["precisionType"] = "Decimal";
  JSONTEST_ASSERT_THROWS(Json::writeString(builder, 0.1));
  builder["precisionType"] = "SIGNIFICANT";
  JSONTEST_ASSERT_THROWS(Json::writeString(builder, 0.1));
  builder["precisionType"] = Json::Value();
  JSONTEST_ASSERT_THROWS(Json::writeString(builder, 0.1));
  builder.settings_.removeMember("precisionType");
  JSONTEST_ASSERT_THROWS(Json::writeString(builder, 0.1));
#endif
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest,
                       test_r5_special_floats_keep_shortest) {
  Json::StreamWriterBuilder builder;
  builder["useSpecialFloats"] = true;
  JSONTEST_ASSERT_STRING_EQUAL("1.1", Json::writeString(builder, 1.1));
  JSONTEST_ASSERT_STRING_EQUAL("1234.5", Json::writeString(builder, 1234.5));
  JSONTEST_ASSERT_STRING_EQUAL("1e-05", Json::writeString(builder, 1e-5));
  JSONTEST_ASSERT_STRING_EQUAL(
      "NaN",
      Json::writeString(builder, std::numeric_limits<double>::quiet_NaN()));
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest,
                       test_r6_builder_precision_keeps_fixed_digits) {
  Json::StreamWriterBuilder builder;
  JSONTEST_ASSERT_STRING_EQUAL("0.1", Json::writeString(builder, 0.1));
  builder["precision"] = 17;
  JSONTEST_ASSERT_STRING_EQUAL("0.10000000000000001",
                               Json::writeString(builder, 0.1));
  builder["precision"] = Json::Value(17u);
  JSONTEST_ASSERT_STRING_EQUAL("0.10000000000000001",
                               Json::writeString(builder, 0.1));
  builder["precision"] = Json::Value(17.0);
  JSONTEST_ASSERT_STRING_EQUAL("0.10000000000000001",
                               Json::writeString(builder, 0.1));
  builder["precision"] = 40;
  JSONTEST_ASSERT_STRING_EQUAL("0.10000000000000001",
                               Json::writeString(builder, 0.1));
  builder["precision"] = 0;
  JSONTEST_ASSERT_STRING_EQUAL("1.0", Json::writeString(builder, 1.1));
  builder["precision"] = 3;
  JSONTEST_ASSERT_STRING_EQUAL("0.333", Json::writeString(builder, 1.0 / 3));
  builder["precision"] = 2;
  builder["precisionType"] = "decimal";
  JSONTEST_ASSERT_STRING_EQUAL("0.67", Json::writeString(builder, 2.0 / 3));
  builder["precision"] = 40;
  JSONTEST_ASSERT_STRING_EQUAL("0.10000000000000001",
                               Json::writeString(builder, 0.1));
#if JSON_USE_EXCEPTION
  builder["precision"] = -1;
  JSONTEST_ASSERT(writeThrowsLogicError(builder, 0.1));
  builder["precision"] = "17";
  JSONTEST_ASSERT(writeThrowsLogicError(builder, 0.1));
#endif
}

JSONTEST_FIXTURE_LOCAL(ShortestDoublesTest,
                       test_r6_value_to_string_precision_argument) {
  JSONTEST_ASSERT_STRING_EQUAL("0.1", Json::valueToString(0.1));
  JSONTEST_ASSERT_STRING_EQUAL("0.10000000000000001",
                               Json::valueToString(0.1, 17));
  JSONTEST_ASSERT_STRING_EQUAL("0.10000000000000000555",
                               Json::valueToString(0.1, 20));
  JSONTEST_ASSERT_STRING_EQUAL("0.1000000000000000055511151",
                               Json::valueToString(0.1, 25));
  JSONTEST_ASSERT_STRING_EQUAL(
      "0.1000000000000000055511151",
      Json::valueToString(0.1, 25, Json::PrecisionType::decimalPlaces));
  JSONTEST_ASSERT_STRING_EQUAL("1.0", Json::valueToString(1.1, 0));
  JSONTEST_ASSERT_STRING_EQUAL(
      "0.333",
      Json::valueToString(1.0 / 3, 3, Json::PrecisionType::significantDigits));
  JSONTEST_ASSERT_STRING_EQUAL(
      "0.67", Json::valueToString(2.0 / 3, 2, Json::PrecisionType::decimalPlaces));
  JSONTEST_ASSERT_STRING_EQUAL(
      "123.5",
      Json::valueToString(123.456, 1, Json::PrecisionType::decimalPlaces));
}
