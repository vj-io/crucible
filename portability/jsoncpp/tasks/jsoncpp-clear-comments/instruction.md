# Add `countComments` and `clearComments` to `Json::Value`

## Context

The checkout at `/app` is JsonCpp version 1.9.8. The library source is in
`/app/src/lib_json` and its public headers are in `/app/include/json`.

## Why

When a document is parsed with comments collected (the `Json::CharReaderBuilder`
setting `"collectComments"`, `true` by default), each comment is stored on a
`Json::Value`, and `Json::writeString` with a `Json::StreamWriterBuilder` writes
those comments back out. Today the only way to drop them is to call
`setComment` with an empty string for every placement of every value in the
tree, and there is no way to ask how many comments a value or a whole document
carries. Users who want to strip comments before re-serialising, or warn that a
document has comments, have to write that tree walk themselves.

## What to build

Add two public member functions to `Json::Value`, available through
`#include <json/json.h>`: `countComments`, which reports how many comments a
value holds, and `clearComments`, which removes them and reports how many it
removed. Both take a `recursive` flag; when it is `true` they also cover every
array element and object member value inside the value, at any depth. Nothing
else about the value changes.

```cpp
#include <json/json.h>
#include <memory>
#include <string>

Json::CharReaderBuilder builder; // "collectComments" is true by default
std::unique_ptr<Json::CharReader> reader(builder.newCharReader());
const std::string doc = "// settings\n{ \"port\" : 80 // http\n}\n";
Json::Value root;
reader->parse(doc.data(), doc.data() + doc.size(), &root, nullptr);

std::size_t own = root.countComments();       // comments on root itself
std::size_t all = root.countComments(true);   // root and everything inside it
std::size_t removed = root.clearComments(true); // removed == all
// Now root.countComments(true) == 0, and root still holds {"port": 80}.
```

## Requirements

**R1. `countComments` signature.** `Json::Value` has a public `const` member
function named `countComments`. It takes one `bool` parameter, `recursive`,
whose default argument is `false`, and it returns `std::size_t`. It can be
called on a `const Json::Value`. Calling it with no argument is the same as
calling `countComments(false)`.

**R2. `clearComments` signature.** `Json::Value` has a public member function
named `clearComments` that is not `const`, so it cannot be called on a
`const Json::Value`. It takes one `bool` parameter, `recursive`, whose default
argument is `false`, and it returns `std::size_t`. Calling it with no argument
is the same as calling `clearComments(false)`.

**R3. What one comment is.** A value holds one comment for each of the three
placements `Json::commentBefore`, `Json::commentAfterOnSameLine` and
`Json::commentAfter` for which `hasComment` returns `true`. A value therefore
holds 0 to 3 comments of its own: a value with all three placements set holds
3, not 1, even when all three hold the same text. The text does not matter: a
placement whose comment is only its delimiters, such as `//` or an empty block
comment `/**/` or `/* */`, or a single character, such as `/`, holds one
comment, and so does a placement whose comment spans several lines (for
example `"// one\n// two"`). A placement that
was never set, or whose comment was set to an empty string (for example
`v.setComment(Json::String(""), Json::commentAfter)`), holds no comment.

**R4. Counting own comments.** `countComments(false)` returns the number of
comments the value itself holds. Comments held by its array elements or object
member values are not counted; an array whose elements have comments but which
has none of its own returns 0.

**R5. Counting recursively.** `countComments(true)` returns the number of
comments the value itself holds plus the comments held by every array element
and every object member value inside it, at any nesting depth (arrays inside
objects inside arrays, and so on). This includes members whose names contain a
NUL (`'\0'`) character.

**R6. Own comments removed.** After `clearComments(false)` or
`clearComments(true)`, `hasComment(p)` returns `false` and `getComment(p)`
returns an empty string for each of the three placements of the value the
function was called on.

**R7. Non-recursive clear keeps nested comments.** `clearComments(false)` leaves
the comments of every array element and object member value inside the value,
at any depth, unchanged: their `getComment` returns the same text as before the
call.

**R8. Recursive clear removes nested comments.** After `clearComments(true)`, no
array element or object member value inside the value, at any nesting depth,
holds a comment in any placement. This includes members whose names contain a
NUL (`'\0'`) character.

**R9. Return value of `clearComments`.** `clearComments(recursive)` returns the
number of comments it removed: the comments the value itself held, plus, when
`recursive` is `true`, the comments held by all values inside it. This equals
what `countComments(recursive)` returned just before the call. A value without
comments returns 0, so a second identical call right after the first returns
0, while `clearComments(true)` after `clearComments(false)` returns the number
of comments still held inside the value.

**R10. Every value type.** Both functions accept values of every type (null,
integer, unsigned integer, real, string, boolean, array, object), including
empty arrays and empty objects, and never throw. For a value that is neither an
array nor an object, and for an empty array or empty object, `recursive` has no
effect: `true` and `false` give the same result.

**R11. Payload unchanged.** `clearComments` changes nothing but comments.
Afterwards the value has the same type, the same member names and the same
element and member data as before, and it compares equal (`==`) to a copy of
the value taken before the call. Source offsets are kept too: `getOffsetStart()`
and `getOffsetLimit()` return the same numbers as before the call, on the value
and on every value inside it.

**R12. Written output.** After `clearComments(true)`, `Json::writeString` with
a `Json::StreamWriterBuilder` writes none of the comments the value or any
value inside it held: it produces exactly the same text as it produces, with
the same builder, for an equal value that holds no comments at any depth. In
particular, for a value parsed with the `Json::CharReaderBuilder` setting
`"collectComments"` set to `true`, the text is the same as for the same
document parsed with `"collectComments"` set to `false`.

## Constraints

- All existing behaviour and all existing tests must keep working; do not
  change existing public functions.
- Use the C++ standard library only (the library builds as C++11); add no
  dependencies and no new source files.
- Build and run the suite from `/app` with
  `cmake --build build && ctest --test-dir build --output-on-failure`.
- Documentation comments on the new functions are welcome; changelog and other
  docs are not required.
