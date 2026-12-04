// Hidden feature tests.
#include "jsontest.h"
#include <json/json.h>

JSONTEST_FIXTURE_LOCAL(CharReaderTest, test_r6_columns_names) {
  Json::CharReaderBuilder builder;
  builder["columns_names_282650"] = true;
  Json::Value invalid;
  JSONTEST_ASSERT(builder.validate(&invalid)) << invalid.toStyledString();
}
