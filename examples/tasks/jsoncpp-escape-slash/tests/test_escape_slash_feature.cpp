// Hidden feature tests for the StreamWriterBuilder "escapeSlash" setting.
// Compiled at the end of src/test_lib_json/main.cpp's translation unit.
#include "jsontest.h"
#include <json/json.h>

struct EscapeSlashTest : JsonTest::TestCase {
  static Json::String write(const Json::Value& value, bool escapeSlash,
                            const char* indentation = "") {
    Json::StreamWriterBuilder builder;
    builder["escapeSlash"] = escapeSlash;
    builder["indentation"] = indentation;
    return Json::writeString(builder, value);
  }
};

JSONTEST_FIXTURE_LOCAL(EscapeSlashTest, test_r1_off_by_default) {
  Json::Value defaults;
  Json::StreamWriterBuilder::setDefaults(&defaults);
  JSONTEST_ASSERT(defaults.isMember("escapeSlash"));
  JSONTEST_ASSERT(defaults["escapeSlash"].isBool());
  JSONTEST_ASSERT_EQUAL(false, defaults["escapeSlash"].asBool());
  Json::StreamWriterBuilder builder;
  builder["indentation"] = "";
  JSONTEST_ASSERT_STRING_EQUAL("\"a/b\"",
                               Json::writeString(builder, Json::Value("a/b")));
  JSONTEST_ASSERT_STRING_EQUAL("\"a/b\"", write(Json::Value("a/b"), false));
  JSONTEST_ASSERT_STRING_EQUAL("\"a/b\"\n", Json::Value("a/b").toStyledString());
  JSONTEST_ASSERT_STRING_EQUAL("\"a/b\"", Json::valueToQuotedString("a/b"));
}

JSONTEST_FIXTURE_LOCAL(EscapeSlashTest, test_r2_escapes_every_slash) {
  JSONTEST_ASSERT_STRING_EQUAL("\"a\\/b\"", write(Json::Value("a/b"), true));
  JSONTEST_ASSERT_STRING_EQUAL("\"\\/\\/x\\/\"",
                               write(Json::Value("//x/"), true));
  JSONTEST_ASSERT_STRING_EQUAL("\"\\/\"", write(Json::Value("/"), true));
  JSONTEST_ASSERT_STRING_EQUAL("\"plain\"", write(Json::Value("plain"), true));
}

JSONTEST_FIXTURE_LOCAL(EscapeSlashTest, test_r3_escapes_member_names) {
  Json::Value object;
  object["a/b"] = "c/d";
  JSONTEST_ASSERT_STRING_EQUAL("{\"a\\/b\":\"c\\/d\"}", write(object, true));
  Json::Value array;
  array.append("/");
  array.append(1);
  JSONTEST_ASSERT_STRING_EQUAL("[\"\\/\",1]", write(array, true));
}

JSONTEST_FIXTURE_LOCAL(EscapeSlashTest, test_r4_other_escapes_unchanged) {
  JSONTEST_ASSERT_STRING_EQUAL("\"\\\"\\/\\\\\\n\"",
                               write(Json::Value("\"/\\\n"), true));
  Json::StreamWriterBuilder builder;
  builder["escapeSlash"] = true;
  builder["indentation"] = "";
  builder["emitUTF8"] = true;
  JSONTEST_ASSERT_STRING_EQUAL("\"\xC3\xA9\\/\"",
                               Json::writeString(builder, Json::Value("\xC3\xA9/")));
  builder["emitUTF8"] = false;
  JSONTEST_ASSERT_STRING_EQUAL("\"\\u00e9\\/\"",
                               Json::writeString(builder, Json::Value("\xC3\xA9/")));
}

JSONTEST_FIXTURE_LOCAL(EscapeSlashTest, test_r5_indented_output) {
  Json::Value object;
  object["k/"] = "/v";
  JSONTEST_ASSERT_STRING_EQUAL("{\n  \"k\\/\" : \"\\/v\"\n}",
                               write(object, true, "  "));
}

JSONTEST_FIXTURE_LOCAL(EscapeSlashTest, test_r6_validate_accepts_setting) {
  Json::StreamWriterBuilder builder;
  builder["escapeSlash"] = true;
  Json::Value invalid;
  JSONTEST_ASSERT(builder.validate(&invalid)) << invalid.toStyledString();
  JSONTEST_ASSERT(invalid.empty());
}

JSONTEST_FIXTURE_LOCAL(EscapeSlashTest, test_r7_output_reads_back) {
  Json::Value object;
  object["path/to"] = "/usr/local/";
  const Json::String text = write(object, true);
  JSONTEST_ASSERT(text.find("\\/") != Json::String::npos) << text;
  Json::CharReaderBuilder reader;
  Json::Value back;
  Json::String errors;
  std::istringstream in(text);
  JSONTEST_ASSERT(Json::parseFromStream(reader, in, &back, &errors)) << errors;
  JSONTEST_ASSERT(back == object);
}
