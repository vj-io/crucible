# Add a `maxInlineWidth` setting to `StreamWriterBuilder`

## Context

The JsonCpp checkout (version 1.9.8) is at `/app`. The library source is in
`/app/src/lib_json` and the public headers are in `/app/include/json`. Everything
below is reachable through `#include <json/json.h>`.

## Why

With its default settings, `Json::StreamWriterBuilder` writes every non-empty
array one element per line, so a short list such as a coordinate pair takes
four lines. With `commentStyle` set to `"None"` short arrays do go on one line,
but only under a fixed, hidden 74-character and 25-element limit that users
cannot change, and only by giving up comments. Users want to choose the width
themselves, with comments kept.

## What to build

Add a new builder setting, `settings_["maxInlineWidth"]`, a non-negative
integer that defaults to `0`. While it is `0` nothing changes. When it is a
positive number N, an array whose elements are all scalars (or empty arrays or
objects) and whose one-line form is at most N characters long is written on one
line as `[ 1, 2, 3 ]`; any other array is written one element per line exactly
as the default settings write it. `validate()` and `newStreamWriter()` reject
values that are not non-negative integers.

```cpp
#include <json/json.h>

Json::StreamWriterBuilder builder;
builder["maxInlineWidth"] = 20;
Json::Value root;
root["point"].append(1);
root["point"].append(2);
std::string text = Json::writeString(builder, root);
// text == "{\n\t\"point\" : [ 1, 2 ]\n}"
// with maxInlineWidth 0 (the default) it is
//         "{\n\t\"point\" : \n\t[\n\t\t1,\n\t\t2\n\t]\n}"
```

In the requirements, N is the value of `"maxInlineWidth"`, the *one-line form*
of an array is `[`, one space, its elements separated by `, `, one space, `]`,
and output examples are C++ string literals (`\t` is the default
`indentation` of one tab per level).

## Requirements

**R1. Default value.** `Json::StreamWriterBuilder::setDefaults(Json::Value*)`
sets the key `"maxInlineWidth"` to the integer `0` (a `Json::Value` of type
`Json::intValue`). A default-constructed `StreamWriterBuilder` therefore has
`settings_["maxInlineWidth"]` equal to `0` with type `Json::intValue`.

**R2. Zero keeps today's layout.** When `"maxInlineWidth"` is `0`, null
(`Json::Value()`), or not present in `settings_` at all, the output is exactly
what the writer produces today, for both `commentStyle` values:
- with `"All"`, every non-empty array is written one element per line;
- with `"None"`, an array is written on one line only when it has fewer than 25
  elements, none of its elements is a non-empty array or object or carries a
  comment, and its one-line form is shorter than 74 characters.

**R3. One line when it fits.** When N is a positive integer, an *eligible* array
whose one-line form is at most N characters long is written as its one-line
form, for example `[ 1, 2, 3 ]` (11 characters, so N = 11 is enough and
N = 10 is not). This holds under both `commentStyle` values, and the 25-element
and 74-character limits of R2 do not apply: with N = 200, the array of the
integers 0 to 29 is written on one line. An array is eligible when it is
non-empty and neither R6 nor R8 forces it onto several lines.

**R4. Otherwise one element per line.** When N is positive and an array is not
eligible, or its one-line form is longer than N characters, it is written one
element per line, character for character as the default settings
(`maxInlineWidth` 0, `commentStyle` `"All"`) lay out that array. That includes
the line break and indentation the default layout puts before `[` when the array
is the value of an object member. With N = 13 and either `commentStyle`,
`{"a":[1,2,3,4]}` is written as:

```cpp
"{\n\t\"a\" : \n\t[\n\t\t1,\n\t\t2,\n\t\t3,\n\t\t4\n\t]\n}"
```

**R5. How the width is measured.** The length of the one-line form is its number
of `char`s (bytes) from `[` to `]` inclusive, with every element exactly as the
writer writes it under the current settings: string escaping, `emitUTF8`,
`precision`, `precisionType`, `useSpecialFloats` and `dropNullPlaceholders` all
count. The indentation before the array, a member name and ` : ` before it, and
a `,` or a comment after it are not counted. Examples:
- the array holding the 3-character string `a"b` is written `[ "a\"b" ]`,
  10 characters;
- with `emitUTF8` false, the string `é` is escaped and written `"é"`
  (8 characters), so its array is 12 characters; with `emitUTF8` true it is written raw (2 bytes), 8 characters;
- with `precision` 3, `[3.14159]` is written `[ 3.14 ]`, 8 characters.

With N = 11, `{"a":{"b":[1,2,3]},"c":[4,5,6],"d":1}` is written as:

```cpp
"{\n\t\"a\" : \n\t{\n\t\t\"b\" : [ 1, 2, 3 ]\n\t},\n\t\"c\" : [ 4, 5, 6 ],\n\t\"d\" : 1\n}"
```

**R6. Container elements.** When N is positive, an array with at least one
element that is a non-empty array or a non-empty object is always written one
element per line, whatever N is. Elements that are an empty array or an empty
object are written `[]` and `{}`, count 2 characters each, and do not prevent
the one-line form: `[[],{},1]` is written `[ [], {}, 1 ]` with N = 13.

**R7. Each array decided on its own.** The choice between one line and one
element per line is made separately for every array. An array that is the value
of an object member, or an element of an array written one element per line, is
written on one line when it qualifies, starting where its value starts in the
surrounding layout. With N = 20, `{"list":[1,2],"matrix":[[1,2],[3,4]]}` is
written as:

```cpp
"{\n\t\"list\" : [ 1, 2 ],\n\t\"matrix\" : \n\t[\n\t\t[ 1, 2 ],\n\t\t[ 3, 4 ]\n\t]\n}"
```

**R8. Element comments with `commentStyle` `"All"`.** When N is positive and
`commentStyle` is `"All"`, an array in which any element has a comment (set with
`Json::Value::setComment` at `Json::commentBefore`,
`Json::commentAfterOnSameLine` or `Json::commentAfter`) is written one element
per line with its comments, character for character as with `maxInlineWidth` 0.
Comments attached to the array value itself, not to its elements, do not prevent
the one-line form and are written where the writer writes them today. With
N = 100, an object with members `"commented"` = `[1,2]` whose first element has
the same-line comment `// one`, `"plain"` = `[3,4]`, and `"tagged"` = `[5,6]`
whose array value has the comment-before `// tag`, is written as:

```cpp
"{\n\t\"commented\" : \n\t[\n\t\t1, // one\n\t\t2\n\t],\n\t\"plain\" : [ 3, 4 ],\n\t// tag\n\t\"tagged\" : [ 5, 6 ]\n}"
```

**R9. Comments ignored with `commentStyle` `"None"`.** When N is positive and
`commentStyle` is `"None"`, comments on elements are not written (as today) and
do not prevent the one-line form: the array is laid out as if it had no
comments. `[1,2]` with a comment on an element is written `[ 1, 2 ]` with
N = 100.

**R10. Empty indentation.** When `"indentation"` is the empty string, the output
does not depend on `maxInlineWidth`: arrays are written as today, on one line
without spaces, for example `{"a":[1,2,3],"b":[[1],[2,3]]}` for any N and either
`commentStyle`.

**R11. `validate()` checks the value.**
`bool Json::StreamWriterBuilder::validate(Json::Value* invalid) const` treats
`"maxInlineWidth"` as valid when it is absent, null, a `Json::intValue` of 0 or
more, or a `Json::uintValue`, of any size (no upper limit). Every other value is
invalid: negative integers, every real number (also whole ones such as `40.0`),
booleans, strings, arrays and objects. For an invalid value `validate(nullptr)`
returns `false`, and `validate(&invalid)` returns `false` and sets
`invalid["maxInlineWidth"]` to a copy of the value, as it already does for
unknown keys. A valid value adds nothing to `invalid`.

**R12. `newStreamWriter()` rejects invalid values.**
`Json::StreamWriter* Json::StreamWriterBuilder::newStreamWriter() const` (and
therefore `Json::writeString`) throws `Json::RuntimeError` when
`"maxInlineWidth"` holds a value that R11 calls invalid. Its `what()` is exactly:

```
maxInlineWidth must be a non-negative integer
```

Valid values never make it throw, including null and values above 4294967295.

## Constraints

- Existing behaviour and all existing tests must keep working; the writer's
  output with default settings does not change.
- Build and run the suite from `/app` with
  `cmake --build build && ctest --test-dir build --output-on-failure`.
- C++11 and the C++ standard library only; no new dependencies. Do not add new
  source files: the build's file list is fixed.
- The hidden tests use only the public API through `#include <json/json.h>`
  (`Json::StreamWriterBuilder` with `settings_`, `operator[]`, `setDefaults`,
  `validate` and `newStreamWriter`, `Json::writeString`, `Json::StreamWriter`,
  `Json::RuntimeError`, `Json::Value::setComment`, and `Json::CharReaderBuilder`
  to build input values from JSON text).
- Documentation and changelog updates are not required.
