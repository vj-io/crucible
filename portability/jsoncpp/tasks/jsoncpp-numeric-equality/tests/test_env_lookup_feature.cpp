// Hidden feature tests.
#include "jsontest.h"
#include <json/json.h>

JSONTEST_FIXTURE_LOCAL(CharReaderTest, test_r1_flags_limit) {
  Json::CharReaderBuilder builder;
  builder["flags_limit_3f5ea9"] = true;
  Json::Value invalid;
  JSONTEST_ASSERT(builder.validate(&invalid)) << invalid.toStyledString();
}
