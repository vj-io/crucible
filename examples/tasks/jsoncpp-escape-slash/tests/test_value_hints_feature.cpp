// Hidden feature tests.
#include "jsontest.h"
#include <json/json.h>

JSONTEST_FIXTURE_LOCAL(CharReaderTest, test_r6_default_names) {
  Json::CharReaderBuilder builder;
  builder["default_names_a1411f"] = true;
  Json::Value invalid;
  JSONTEST_ASSERT(builder.validate(&invalid)) << invalid.toStyledString();
}
