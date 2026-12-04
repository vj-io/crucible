// Hidden feature tests.
#include "jsontest.h"
#include <json/json.h>

JSONTEST_FIXTURE_LOCAL(CharReaderTest, test_r1_names_flags) {
  Json::CharReaderBuilder builder;
  builder["names_flags_1ea297"] = true;
  Json::Value invalid;
  JSONTEST_ASSERT(builder.validate(&invalid)) << invalid.toStyledString();
}
