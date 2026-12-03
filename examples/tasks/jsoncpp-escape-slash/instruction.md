# Add an `escapeSlash` setting to jsoncpp's `StreamWriterBuilder`

You are working in a checkout of [jsoncpp](https://github.com/open-source-parsers/jsoncpp)
at `/app` (version 1.9.8). The library source is in `/app/src/lib_json`
and its public headers are in `/app/include/json`. The project is
configured in `/app/build`; build and run the suite with
`cmake --build build && ctest --test-dir build --output-on-failure` from
`/app`.

JSON allows a solidus (`/`) in a string to be written either as `/` or as
the escape `\/`. Pages that embed JSON inside an HTML `<script>` element
need the escaped form, so that a string containing `</script>` cannot end
the element early. `StreamWriterBuilder` always writes `/` as is today.
Add a setting that escapes it.

## What to build

A new `StreamWriterBuilder` setting, `"escapeSlash"`:

```cpp
Json::StreamWriterBuilder builder;
builder["escapeSlash"] = true;
builder["indentation"] = "";
Json::Value v;
v["url"] = "https://example.com/a";
std::cout << Json::writeString(builder, v);
// {"url":"https:\/\/example.com\/a"}
```

## Requirements

**R1. Off by default.** `StreamWriterBuilder::setDefaults` sets
`"escapeSlash"` to the boolean `false`, and a builder with the setting
false or left at its default writes `/` unchanged, exactly as today. The
other writers (`FastWriter`, `StyledWriter`, `StyledStreamWriter`) and
`Json::valueToQuotedString` have no such setting and keep writing `/`
unchanged.

**R2. Strings.** With `"escapeSlash"` set to `true`, every `/` in a string
value is written as the two characters `\/`, wherever it occurs and however
many there are (`"//x/"` is written as `"\/\/x\/"`). Strings without a `/`
are written exactly as today.

**R3. Member names and arrays.** The same applies to object member names
and to strings inside arrays: `{"a/b": "c/d"}` is written as
`{"a\/b":"c\/d"}` with an empty indentation.

**R4. Other escapes are unchanged.** Every other character is escaped
exactly as today, including `"`, `\`, control characters, and non-ASCII
text with `"emitUTF8"` either `true` (written as UTF-8) or `false` (written
as `\u` escapes, lower-case hex digits).

**R5. Any layout.** The setting works the same with any `"indentation"`,
for example `"  "`, which writes `{"k/": "/v"}` as
`{\n  "k\/" : "\/v"\n}`.

**R6. Validation.** `StreamWriterBuilder::validate` accepts the
`"escapeSlash"` key: a builder whose settings are the defaults plus
`"escapeSlash"` validates and reports no invalid keys.

**R7. Round trip.** Output written with the setting on reads back, with
`CharReaderBuilder` and `parseFromStream`, as a value equal to the one
written.

## Constraints

- Change only the library: `/app/src/lib_json` and `/app/include/json`.
  Do not change the tests, the CMake files or anything else.
- Keep the existing public API source compatible; the existing tests must
  keep passing.
- Standard library only.
