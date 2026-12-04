# Add an `allowHexNumbers` reader setting

## Context

The JsonCpp checkout (version 1.9.8) is at `/app`. The library source is in
`/app/src/lib_json` and the public headers are in `/app/include/json`. All
names below are available through `#include <json/json.h>`.

## Why

Configuration files and tool output often carry bit masks, colours and
identifiers written in hexadecimal, such as `0xFF00`. Strict JSON has no
hexadecimal numbers, so today users must quote these values and convert the
strings themselves. JsonCpp already offers opt-in relaxations of the JSON
grammar through `CharReaderBuilder` settings (comments, single quotes,
special floats); hexadecimal integers belong in the same family.

## What to build

Add a boolean `CharReaderBuilder` setting, `"allowHexNumbers"`, that is off
by default. When it is on, a `CharReader` made by that builder accepts
hexadecimal integer literals such as `0x1F` and `-0x10` wherever a JSON
number may appear and decodes them to 64-bit integer `Json::Value`s. A
literal with no digits, or one whose value does not fit in 64 bits, is a
parse error.

```cpp
#include <json/json.h>

Json::CharReaderBuilder builder;
builder["allowHexNumbers"] = true;
std::unique_ptr<Json::CharReader> reader(builder.newCharReader());

const std::string doc = R"({"mask": 0xFF00, "offset": -0x10})";
Json::Value root;
Json::String errs;
bool ok = reader->parse(doc.data(), doc.data() + doc.size(), &root, &errs);
// ok == true
// root["mask"] is a Json::intValue equal to 65280
// root["offset"] is a Json::intValue equal to -16
```

## Requirements

**R1. Valid setting key.** `"allowHexNumbers"` is a recognized setting:
`bool CharReaderBuilder::validate(Json::Value* invalid) const` returns `true`
for a builder whose settings contain `"allowHexNumbers"` set to `true` or to
`false` (with all other settings valid). It does not add the key to
`*invalid`, which stays empty, and `validate(nullptr)` also returns `true`.

**R2. Off by default.** `static void CharReaderBuilder::setDefaults(Json::Value* settings)`
sets `(*settings)["allowHexNumbers"]` to the boolean `false`, replacing an
earlier `true`, so a newly
constructed `CharReaderBuilder` has `settings_["allowHexNumbers"]` present
and equal to `false`. While the setting is `false`, the reader behaves
exactly as it does today, whatever the other settings are (for example
with `allowSpecialFloats` or `allowComments` set to `true`): documents such
as `[0x1F]`, `[-0x10]`, `[0X0]` and `{"a": 0xA}` fail to parse (`parse()`
returns `false`). Settings that lack the `"allowHexNumbers"` member (for
example after `settings_.removeMember("allowHexNumbers")`) behave as if it
were `false`. "Exactly as today" includes the error messages and the
documents that parse today: the number still ends at the `0` before the
`x`, so `[0x1F]` fails with the same `errs` as today
(`* Line 1, Column 3\n  Missing ',' or ']' in array declaration\n`), and with
the default `"failIfExtra": false` the root document `0x1F` still parses
successfully as the integer 0.

**R3. Strict presets turn it off.** `CharReaderBuilder::strictMode(Json::Value*)`
and `CharReaderBuilder::ecma404Mode(Json::Value*)` each set
`"allowHexNumbers"` to the boolean `false`, adding the member when the
settings lack it (for example on an empty `Json::Value`) and replacing an
earlier `true`.
Setting it to `true` after calling a preset enables hexadecimal literals
while the preset's other settings still apply. For example, after
`strictMode()` and then `"allowHexNumbers" = true`, `{"a": 0x1F}` parses
with `root["a"]` equal to 31, and the document `0x1F` still fails because
`strictRoot` requires an array or object at the root.

**R4. Hexadecimal literals.** When `"allowHexNumbers"` is `true`, wherever a
JSON number may appear (the root value, an array element, an object member
value) the reader accepts a hexadecimal literal:

- an optional `-`, then a single `0`, then `x` or `X`, then one or more
  hexadecimal digits (`0`-`9`, `a`-`f`, `A`-`F`, in any mix of case), with
  nothing between these parts;
- the literal ends at its last hexadecimal digit. Note that `e` and `E` are
  digits, so `0x1e5` is 485, not an exponent.
- whatever may follow a decimal number may follow a literal: JSON whitespace
  (space, tab, carriage return, line feed), `,`, `]`, `}`, the end of the
  input, and, when `allowComments` is on, a comment, so `{"a": 0x1F` + line
  feed + `}`, `[0x1F/*c*/]` and `[0x1F// c` + line feed + `]` parse.
  With `"failIfExtra"` `false`, text after a root literal is ignored, as it
  is after a root decimal number: the root documents `0x1Fzz` and `31zz`
  both parse as 31, `-0x10zz` as -16 and `0x1G` as 1.
- the literal never extends past the end of the input given to `parse()`:
  parsing only the first 4 characters of the buffer `0x1F00` gives 31, and
  parsing only its first character (`0`) gives 0, as does parsing only the
  first 2 characters (`-0`) of `-0x1F00`.

The value is the digits read in base 16, negated when `-` is present.
Leading zeros are allowed, in any number (thousands of them included), and
do not affect the value or the range (`0x00000000000000000000001` is 1). The resulting `Json::Value`
has this type (`Value::type()`):

- a literal without `-` whose value is at most 9223372036854775807
  (`0x7FFFFFFFFFFFFFFF`) is a `Json::intValue`;
- a literal without `-` whose value is from 9223372036854775808
  (`0x8000000000000000`) to 18446744073709551615 (`0xFFFFFFFFFFFFFFFF`) is a
  `Json::uintValue`;
- a literal with `-` is a `Json::intValue` (`-0x0` is the integer 0, and
  `-0x8000000000000000` is -9223372036854775808).

A hexadecimal literal is never decoded as a double.

Anything else is not a hexadecimal literal, and the document fails to parse
as it would today. In particular these documents fail: `[+0x1F]` (no `+`
sign), `[00x1]` (more than one leading `0`), `[- 0x1]` (space after `-`),
`[0x1.8]` (no fraction), `[0x1p4]` and `[0x1E+5]` (no exponent),
`[0x1G]` and `[0x1g]` (a non-digit after the literal), `[0xFFu]`, `[0x1L]`,
`[0x1UL]`, `[0x1LL]` and `[0xFFULL]` (no integer suffix), `[0xFFFF_0000]`
and `[0xFF'FF]` (no digit separator), `[1x1]`, `[0b101]`, `[x1F]`.

The setting does not change object member names: with `"allowNumericKeys"`
`false`, `{0x1F: 1}` and `{1: 2}` still fail to parse.

Decimal numbers are parsed exactly as before while the setting is on: in
`[0x10, 16, 0, -0, 0.5, 1e2]` the first four elements are `Json::intValue`
16, 16, 0 and 0, and the last two are the doubles 0.5 and 100.0. Decimals
that decode as doubles today still do: `0e5`, `0E2` and `-0e5` are doubles
equal to 0, and decimal integers too large for 64 bits, such as
`18446744073709551616` and `-9223372036854775809`, are doubles, not errors.
Decimals with leading zeros, which the reader accepts today, are unchanged
too: `[01, -007, 00.5]` gives the integers 1 and -7 and the double 0.5.

**R5. Missing digits.** When `"allowHexNumbers"` is `true`, a `0x` or `0X`
prefix (optionally after `-`) that is not followed by a hexadecimal digit
makes `parse()` return `false` with exactly one error whose message is

```
'<text>' is not a number.
```

where `<text>` is the sign (if any) and the prefix exactly as written,
without whatever follows it. The error is located at the first character
of the literal (the `-` when present). The `errs` string written by
`CharReader::parse()` therefore looks like this (each line ends with `\n`):

| Document     | `errs`                                              |
|--------------|-----------------------------------------------------|
| `[0x]`       | `* Line 1, Column 2\n  '0x' is not a number.\n`     |
| `[0X]`       | `* Line 1, Column 2\n  '0X' is not a number.\n`     |
| `[-0x]`      | `* Line 1, Column 2\n  '-0x' is not a number.\n`    |
| `0x`         | `* Line 1, Column 1\n  '0x' is not a number.\n`     |
| `{"a": 0x}`  | `* Line 1, Column 7\n  '0x' is not a number.\n`     |
| `[1, -0X ]`  | `* Line 1, Column 5\n  '-0X' is not a number.\n`    |
| `[0xZ]`      | `* Line 1, Column 2\n  '0x' is not a number.\n`     |

The same rule makes `[0x 1]` and `[0x-1]` fail.

**R6. Out of range.** When `"allowHexNumbers"` is `true`, a literal without
`-` whose value is greater than 18446744073709551615
(`0xFFFFFFFFFFFFFFFF`), or a literal with `-` whose digits are greater than
9223372036854775808 (`0x8000000000000000`), makes `parse()` return `false`
with exactly one error whose message is

```
'<text>' is out of range for a 64-bit integer.
```

where `<text>` is the whole literal exactly as written: the sign, the
prefix and every digit, leading zeros included, and also the digits after
the point where the value leaves the range. The error is located at the
first character of the literal. Examples of the `errs` string (each line
ends with `\n`):

| Document                                | `errs`                                                                              |
|-----------------------------------------|-------------------------------------------------------------------------------------|
| `[0x10000000000000000]`                 | `* Line 1, Column 2\n  '0x10000000000000000' is out of range for a 64-bit integer.\n` |
| `[0x100000000000000000]`                | `* Line 1, Column 2\n  '0x100000000000000000' is out of range for a 64-bit integer.\n` |
| `[-0x8000000000000001]`                 | `* Line 1, Column 2\n  '-0x8000000000000001' is out of range for a 64-bit integer.\n` |
| `[-0xFFFFFFFFFFFFFFFF]`                 | `* Line 1, Column 2\n  '-0xFFFFFFFFFFFFFFFF' is out of range for a 64-bit integer.\n` |
| `[0x00000000000000010000000000000000]`  | `* Line 1, Column 2\n  '0x00000000000000010000000000000000' is out of range for a 64-bit integer.\n` |
| `{"n": 0x123456789ABCDEF01}`            | `* Line 1, Column 7\n  '0x123456789ABCDEF01' is out of range for a 64-bit integer.\n` |

## Constraints

- All existing behaviour and tests must keep working. Build and run the
  suite from `/app` with
  `cmake --build build && ctest --test-dir build --output-on-failure`.
- Use the C++ standard library only (C++11, as the library is built); add
  no dependencies and no new source files.
- The deprecated `Json::Reader` and `Json::Features` do not change.
- No documentation pages or changelog entries are needed.
