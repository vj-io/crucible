# Line, column and detail positions in structured parse errors

## Context

The JsonCpp checkout (version 1.9.8) is at `/app`. The library source is in
`/app/src/lib_json` and its public headers are in `/app/include/json`.

## Why

`CharReader::getStructuredErrors()` and the legacy
`Reader::getStructuredErrors()` report each parse error as a byte range
(`offset_start`, `offset_limit`) and a message. Tools that show errors to
people (editors, linters, configuration loaders) need line and column numbers,
and today they must either recount lines themselves, with rules that can
disagree with JsonCpp's own formatted messages, or parse the
`"* Line L, Column C"` text. Some errors also point at a more precise
location (`"See Line L, Column C for detail."`) that the structured form
does not expose at all.

## What to build

Extend both `Json::CharReader::StructuredError` and
`Json::Reader::StructuredError` (available through `#include <json/json.h>`)
with the 1-based line and column of where each error starts and ends, and
with the error's detail location as a byte offset, line and column. Both
`CharReader::getStructuredErrors()` and `Reader::getStructuredErrors()` fill
the new members, using exactly the line and column numbers that the
formatted error messages already print. The existing members, the formatted
messages and every other behaviour stay as they are.

```cpp
#include <json/json.h>
#include <memory>
#include <string>

Json::CharReaderBuilder builder;
std::unique_ptr<Json::CharReader> reader(builder.newCharReader());
const std::string doc = "{\n  \"key\" : \"bad\\q\"\n}";
Json::Value root;
Json::String errs;
reader->parse(doc.data(), doc.data() + doc.size(), &root, &errs);
// errs == "* Line 2, Column 11\n"
//         "  Bad escape sequence in string\n"
//         "See Line 2, Column 17 for detail.\n"
Json::CharReader::StructuredError e = reader->getStructuredErrors()[0];
// e.offset_start == 12   e.line_start == 2   e.column_start == 11
// e.offset_limit == 19   e.line_limit == 2   e.column_limit == 18
// e.offset_detail == 18  e.line_detail == 2  e.column_detail == 17
```

### Definitions

- **Text**: the bytes whose offsets the reader reports. When a `CharReader`
  skips a leading UTF-8 byte order mark (setting `"skipBom"`, `true` by
  default), the text starts at the first byte after the mark, exactly as
  `offset_start` already does.
- **Line break**: a LF byte (`\n`); the two-byte pair CR LF (`\r\n`), which
  is a single line break; or a CR byte (`\r`) that is not followed by LF.
  A LF that follows a CR LF pair, or a CR that follows a LF, starts a new
  line break of its own.
- **Position of a byte offset `o`**: the pair (line, column) where line is
  1 plus the number of line breaks in the text before `o`, and column is 1
  plus the number of bytes between the start of that line and `o`. A line
  starts at the beginning of the text and immediately after each line break.
  The first byte of the text is at line 1, column 1. An offset equal to the
  length of the text has the position just past the last byte. An offset
  that points at the LF of a CR LF pair counts that pair as a line break
  before it, so its position is column 0 of the next line, which is what the
  formatted messages already print for it.
- **Detail location**: a second, more precise location that some errors
  carry. It is the location that the formatted messages report in a line
  `See Line L, Column C for detail.` (for example the offending character of
  a bad escape sequence, or the control character inside a string). An error
  added with `Reader::pushError(value, message, extra)` has the detail
  location `extra.getOffsetStart()`. All other errors have none.

## Requirements

R1. **CharReader error members.** `Json::CharReader::StructuredError` has
seven new public data members, declared after `message` and in this order:
`int line_start`, `int column_start`, `int line_limit`, `int column_limit`,
`ptrdiff_t offset_detail`, `int line_detail`, `int column_detail`. The full
member order is therefore `offset_start`, `offset_limit`, `message`,
`line_start`, `column_start`, `line_limit`, `column_limit`, `offset_detail`,
`line_detail`, `column_detail`, and the struct can be brace-initialized with
all ten values in that order. It has no other data members.

R2. **Legacy Reader error members.** `Json::Reader::StructuredError` has the
same seven new members, with the same names, types and order as in R1, and no
other data members.

R3. **Existing initializers keep working.** Both structs remain aggregates.
Brace-initializing either struct with only the three
existing values, `{offset_start, offset_limit, message}`, still compiles and
leaves all seven new members equal to `0` (including `offset_detail`).

R4. **Start position.** For every error returned by
`CharReader::getStructuredErrors()` or `Reader::getStructuredErrors()`,
`line_start` and `column_start` are the line and column of the position of
`offset_start`. This holds whichever `parse` overload produced the errors,
including `Reader::parse(beginDoc, endDoc, root)`, also when the same `Reader`
parsed other text before.

R5. **Limit position.** `line_limit` and `column_limit` are the line and
column of the position of `offset_limit`. Because `offset_limit` is
exclusive, this is the position just after the last byte of the error's
range. When `offset_limit` equals the length of the text, it is the position
just past the last byte of the text; if the text ends with a line break, that
is column 1 of the line after it. A range may span lines: for example the
error for a non-array, non-object root in strict-root mode covers the whole
text, so it starts at line 1, column 1 and ends at the position just past the
last byte.

R6. **Line breaks.** Lines are counted with the line breaks defined above:
`\n` and a lone `\r` each count as one break, and `\r\n` counts as one break,
not two. `\n\r` is two breaks. The byte right after a break is column 1.
No other byte or character is a line break: form feed, vertical tab, U+0085,
U+2028 and U+2029 are not.

R7. **Columns count bytes.** A column counts bytes, not characters: a UTF-8
character of two, three or four bytes advances the column by two, three or
four, and a tab (`\t`) or any other control byte that is not a line break
advances it by exactly one. This holds for the start, limit and detail
columns alike.

R8. **Detail location.** When an error has a detail location,
`offset_detail` is its byte offset from the start of the text (counted the
same way as `offset_start`), and `line_detail` and `column_detail` are the
line and column of its position.

R9. **No detail location.** When an error has no detail location,
`offset_detail` is `-1`, and `line_detail` and `column_detail` are `0`, also
when an earlier error in the same list has a detail location.

R10. **Agreement with formatted messages.** The formatted messages (the
`errs` string filled by `CharReader::parse` and the result of
`Reader::getFormattedErrorMessages()`) are unchanged, and they can be rebuilt
from the structured errors alone: they are the concatenation, over the
elements of `getStructuredErrors()` in order, of

```
* Line <line_start>, Column <column_start>
  <message>
See Line <line_detail>, Column <column_detail> for detail.
```

where the third line is present only when `offset_detail` is not `-1` (so a
detail location at offset `0`, the start of the text, is reported too), every
line (including the last) ends with `\n`, and the numbers are written in
decimal. This holds when there is more than one error, too, and for a
detail location at the LF of a CR LF pair (column 0 of the next line).

R11. **Byte order mark.** When a `CharReader` skips a leading byte order
mark, lines and columns are counted from the first byte after the mark: that
byte is line 1, column 1. This applies to the start, limit and detail
positions. When it does not skip the mark (the setting `"skipBom"` is
`false`), the mark is part of the text: its first byte is line 1, column 1.

R12. **Semantic errors.** An error added with
`Reader::pushError(value, message)` or
`Reader::pushError(value, message, extra)` after a parse has the start
position of `value.getOffsetStart()` and the limit position of
`value.getOffsetLimit()`, computed in the text of that parse. With the
three-argument form, `offset_detail` is `extra.getOffsetStart()` and
`line_detail` and `column_detail` are its position, also when `extra` starts
where `value` starts (for example when it is `value` itself); with the two-argument
form the error has no detail location (R9).

## Constraints

- Every existing test must keep passing; existing code that builds a
  `StructuredError` from three values must keep compiling. Do not change the
  existing members, the error messages or the formatted message text.
- Build and run the suite from `/app` with
  `cmake --build build && ctest --test-dir build --output-on-failure`.
- Use only the C++ standard library (C++11, as the library is built). No new
  dependencies and no new source files.
- Documentation, the changelog and the amalgamated sources need not be
  updated.
