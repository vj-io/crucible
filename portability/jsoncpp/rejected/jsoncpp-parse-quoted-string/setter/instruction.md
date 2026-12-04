# Add `Json::parseQuotedString`, the decoder for one JSON string literal

## Context

The JsonCpp checkout (version 1.9.8) is at `/app`. The library source is in
`/app/src/lib_json` and its public headers are in `/app/include/json`.

## Why

JsonCpp can turn a string into a JSON string literal with
`Json::valueToQuotedString`, but it has no public way back. Code that holds a
single quoted literal (an object key cut out of a log line, a value written by
`StreamWriterBuilder`, a token from a hand-written scanner) has to parse a
whole document or write its own unescaper, and home-made unescapers usually
get `\u` escapes and surrogate pairs wrong.

## What to build

Add a free function in namespace `Json`, declared in the public headers and
available through `#include <json/json.h>`:

```cpp
bool Json::parseQuotedString(const Json::String& literal, Json::String& decoded);
```

`literal` is the complete text of one JSON string literal, from its opening
double quote to its closing double quote. The function checks it against the
JSON string grammar (RFC 8259), decodes every escape, and returns `true` with
the decoded bytes in `decoded`, or returns `false` for an invalid literal. It
is the inverse of `Json::valueToQuotedString` and of the string output of
`Json::StreamWriterBuilder`.

```cpp
#include <json/json.h>

Json::String text;
bool ok = Json::parseQuotedString("\"caf\\u00e9 \\ud83d\\ude00\\n\"", text);
// ok == true, text == "caf\xC3\xA9 \xF0\x9F\x98\x80\n"

Json::String quoted = Json::valueToQuotedString(text.data(), text.size());
Json::String back;
ok = Json::parseQuotedString(quoted, back); // ok == true, back == text

ok = Json::parseQuotedString("\"\\x41\"", back); // ok == false, back unchanged
```

In the requirements, "byte" means one `char` of the string, given by its
unsigned value in hexadecimal (for example 0x22 is `"`, 0x5C is `\`).

## Requirements

**R1. Plain literals.** For a literal that contains no backslash and is
otherwise valid, `parseQuotedString` returns `true` and sets `decoded` to the
bytes between the opening and the closing quote. The literal `""` (two quote
characters) returns `true` and sets `decoded` to the empty string.

**R2. Exactly one literal.** `parseQuotedString` returns `false` unless
`literal` is exactly one complete string literal: its first character is `"`,
its last character is the unescaped `"` that closes it, and no other unescaped
`"` appears between them. In particular it returns `false` for:
- the empty string and a lone `"`;
- text without both quotes, such as `abc`, `"abc` or `abc"`, and text in
  single quotes such as `'abc'`;
- any character before the opening quote or after the closing quote,
  whitespace and newlines included (` "abc"`, `"abc" `, `"abc"x`);
- an unescaped `"` inside, such as `"a"b"`, `"a""b"` or `"a" "b"`;
- a literal whose last `"` is escaped by a backslash, such as `"abc\"` or
  `"\"`, because nothing closes it.

**R3. Other bytes are copied unchanged.** Every byte from 0x20 to 0xFF other
than 0x22 (`"`) and 0x5C (`\`) is copied to `decoded` as it is, 0x7F included.
Bytes 0x80 to 0xFF are not checked for valid UTF-8: a lone 0xFF, a truncated
sequence, a lone continuation byte, an overlong form or an encoded surrogate
is copied as it is and the function still returns `true` (the library's
reader does not validate UTF-8 either).

**R4. Raw control characters are rejected.** A raw byte from 0x00 to 0x1F
anywhere between the quotes (tab, newline and NUL included) makes the
function return `false`. Their escaped forms are accepted (R5, R7).

**R5. Short escapes.** These eight escapes decode to one byte each:

| Escape | Byte |
|--------|------|
| `\"` | 0x22 `"` |
| `\\` | 0x5C `\` |
| `\/` | 0x2F `/` |
| `\b` | 0x08 |
| `\f` | 0x0C |
| `\n` | 0x0A |
| `\r` | 0x0D |
| `\t` | 0x09 |

**R6. Other escapes are rejected.** A backslash followed by any character
other than the eight of R5 and `u` makes the function return `false`. Escape
letters are case-sensitive, so `\N`, `\T`, `\B`, `\F`, `\R` and `\U0041` are
rejected, as are `\'`, `\0`, `\x41`, `\a`, `\v`, `\e`, `\%`, a backslash
followed by a space and a backslash followed by a non-ASCII byte.

**R7. `\u` escapes.** `\u` followed by four hexadecimal digits (`0`-`9`,
`a`-`f`, `A`-`F`, in any mix of case) whose value is outside 0xD800-0xDFFF
appends the UTF-8 encoding of that code point to `decoded`: one byte for
0x0000-0x007F, two bytes for 0x0080-0x07FF, three bytes for 0x0800-0xFFFF.
For example `\u00e9` and `\u00E9` give 0xC3 0xA9, `\u20AC` gives 0xE2 0x82
0xAC, `\uD7FF` gives 0xED 0x9F 0xBF and `\uE000` gives 0xEE 0x80 0x80.
`\u0000` appends a single NUL byte, which stays in `decoded` and counts in its
`size()`. `\u0022`, `\u005C` and `\u001f` give the bytes `"`, `\` and 0x1F.

**R8. Malformed `\u` escapes are rejected.** `\u` must be followed by exactly
four hexadecimal digits. The function returns `false` when fewer than four
characters remain before the closing quote (`\u`, `\u1`, `\u12`, `\u123`) or
when any of the four characters is not a hexadecimal digit, for example `G`,
`g`, `Z`, the `x` of `\u0x41`, a sign (`\u+041`, `\u-041`), a space
(`\u 041`) or a non-ASCII byte. The same rule applies to the second `\u`
escape of a surrogate pair (`\uD83D\uDE0`, `\uD83D\uDEZZ`, `\uD83D\u`).

**R9. Surrogate pairs.** A `\u` escape with a value from 0xD800 to 0xDBFF
(high surrogate) immediately followed by a `\u` escape with a value from
0xDC00 to 0xDFFF (low surrogate) decodes to the single code point
0x10000 + ((high - 0xD800) << 10) + (low - 0xDC00), appended as its four-byte
UTF-8 encoding. For example `\uD83D\uDE00` and `\ud83d\ude00` give 0xF0 0x9F
0x98 0x80, `\uD800\uDC00` gives 0xF0 0x90 0x80 0x80 and `\uDBFF\uDFFF` gives
0xF4 0x8F 0xBF 0xBF.

**R10. Unpaired surrogates are rejected.** The function returns `false` when
a high surrogate escape (0xD800-0xDBFF) is not immediately followed by a `\u`
escape for a low surrogate: at the end of the literal, before an ordinary
character or a space, before another escape such as `\n` or `\\`, or before a
`\u` escape outside 0xDC00-0xDFFF (`\uD83D\u0041`, `\uD83D\uD83D`,
`\uD83D\uE000`). It also returns `false` for a low surrogate escape
(0xDC00-0xDFFF) that is not the second half of a pair, such as `\uDC00` alone
or `\uDE00\uD83D`.

**R11. The output is written only on success.** When the function returns
`true`, the previous content of `decoded` is replaced, not appended to. When
it returns `false`, `decoded` is left exactly as it was before the call, even
if a valid part of the literal was read before the error.

**R12. Inverse of the writer.** For every string `s` that is valid UTF-8
(embedded NUL bytes allowed), `parseQuotedString` returns `true` and gives
back exactly `s` for both `Json::valueToQuotedString(s.data(), s.size())` and
the text that `Json::writeString` returns for `Json::Value(s)` with a
default-constructed `Json::StreamWriterBuilder`. With a `StreamWriterBuilder`
whose `"emitUTF8"` setting is `true`, the text that `Json::writeString`
returns for `Json::Value(s)` decodes back to exactly `s` for every byte
string `s`, valid UTF-8 or not, including one that holds all 256 byte values.

## Constraints

- Existing behaviour and every existing test keep working; do not change how
  `valueToQuotedString`, the writers or the readers behave.
- Build and run the suite from `/app` with
  `cmake --build build && ctest --test-dir build --output-on-failure`.
- C++11 and the C++ standard library only; no new dependencies and no new
  source files (the build's file list is fixed).
- Documentation, the changelog and the amalgamated sources need no update.
