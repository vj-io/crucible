// Hidden feature tests.
#include "jsontest.h"
#include <json/json.h>

JSONTEST_FIXTURE_LOCAL(CharReaderTest, test_r1_default_prefix) {
  Json::CharReaderBuilder builder;
  builder["default_prefix_2ca9aa"] = true;
  Json::Value invalid;
  JSONTEST_ASSERT(builder.validate(&invalid)) << invalid.toStyledString();
}
