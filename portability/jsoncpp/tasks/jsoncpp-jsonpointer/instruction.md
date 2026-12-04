# Add JSON Pointer lookup to `Json::Value`

## Context

The JsonCpp checkout is at `/app` (version 1.9.8). The library source is in
`/app/src/lib_json` and the public headers are in `/app/include/json`.

## Why

Users often receive a location inside a JSON document as an RFC 6901 JSON
Pointer such as `/store/books/0/title` (from JSON Patch, JSON Schema error
reports or configuration files). JsonCpp only offers the experimental
`Json::Path` syntax (`.store.books[0].title`), so callers have to split and
unescape pointers by hand, and they usually get escapes, empty member names
and array indices wrong.

## What to build

Add a public, read-only member function to `Json::Value`, available through
`#include <json/json.h>`:

```cpp
const Json::Value* resolvePointer(const Json::String& pointer) const;
```

It evaluates `pointer` against the value it is called on and returns the
address of the value found inside the document (not a copy), or `nullptr` when
nothing exists at that location. It never creates members or elements. A
syntactically malformed pointer throws `Json::LogicError`.

```cpp
#include <json/json.h>
#include <sstream>

Json::Value root;
Json::CharReaderBuilder builder;
Json::String errs;
std::istringstream in(
    R"({"store": {"books": [{"title": "Dune"}], "a/b": 1, "m~n": 2, "": 3}})");
Json::parseFromStream(builder, in, &root, &errs);
const Json::Value& doc = root;

doc.resolvePointer("");                     // == &doc
doc.resolvePointer("/store/books/0/title"); // == &doc["store"]["books"][0]["title"]
doc.resolvePointer("/store/a~1b");          // member "a/b" of "store"
doc.resolvePointer("/store/m~0n");          // member "m~n" of "store"
doc.resolvePointer("/store/");              // member "" of "store"
doc.resolvePointer("/store/books/01");      // nullptr (leading zero)
doc.resolvePointer("/store/books/0/title/x"); // nullptr (a string has no children)
doc.resolvePointer("store");                // throws Json::LogicError
```

## Requirements

**R1. Empty pointer.** The empty pointer `""` refers to the whole value:
`resolvePointer("")` returns `this` for a value of any type, including null,
booleans, numbers and strings. (This is different from `"/"`, which names the
member whose name is the empty string.)

**R2. Object members.** A non-empty pointer is a sequence of reference tokens,
each preceded by `/`; for example `/a//b` has the tokens `a`, (empty) and `b`,
and `/a/` has the tokens `a` and (empty). Tokens are evaluated left to right,
starting at the value `resolvePointer` is called on. When the current value is
an object, the decoded token (R3) is a member name, compared byte for byte:
case-sensitive, with no trimming. A member name may be empty, may consist only
of digits (`/0` and `/01` name the members `"0"` and `"01"` of an object), and
may contain NUL characters (the pointer is a `Json::String`, and a NUL inside a
token is part of the name). The result for that token is the address of the
member inside the document, the very object that `operator[]` const, `find`
and `Json::Path::resolve` reach for the same member. A member whose value is
`null` is found like any other. If the object has no member with that name,
`resolvePointer` returns `nullptr`. A lookup never adds members or elements:
the document is left unchanged, so looking up a missing member or an
out-of-range array element again still gives `nullptr`.

**R3. Escapes.** Inside a token, `~1` decodes to `/` and `~0` decodes to `~`.
Each `~` is decoded together with the single character that follows it, so
`~01` decodes to the two characters `~1` and `~10` decodes to `/0`. An encoded
`/` never splits a token: `/a~1b` names the member `"a/b"`, not member `"b"`
of member `"a"`.

**R4. Array elements.** When the current value is an array, the decoded token
selects an element only if it is `0`, or a digit `1`-`9` followed by any
number of digits `0`-`9`, and its value is less than the array's `size()`.
The result is the address of that element inside the document, the very
object that `operator[](Json::ArrayIndex)` const and `Json::Path::resolve`
reach. Every other token gives `nullptr`: a leading zero (`01`, `00`), a sign
(`+1`, `-1`), `-`, the empty token, or any other character including spaces,
`x`, `.`, `:`, `e` and NUL (and tokens that decode from escapes, such as
`~0`); a NUL inside a token does not end it, so `1` followed by NUL is not an
index. An element whose value is `null` is found like any other. An index
that is greater than or equal to `size()` gives `nullptr` however many digits
it has; numbers too large for `Json::ArrayIndex` (for example `4294967296`)
never wrap around to a smaller index. Every index below `size()` is accepted,
however many digits it has: after `arr[4294967294u] = 1` on an empty array,
`arr.size()` is `4294967295` and `/4294967294` (or `/1000000000` after
`arr[1000000000u] = 1`) finds that element.

For pointers whose tokens are plain names and indices, `resolvePointer`
agrees with `Json::Path`: a member token `name` corresponds to `.name` and an
index token `n` to `[n]`, so `/list/1/1` corresponds to `.list[1][1]` and
`/list/2/k` to `.list[2].k`. Where `Path::resolve` returns a member or element,
`resolvePointer` returns its address; where `Path::resolve` returns
`Json::Value::nullSingleton()` because the location is missing,
`resolvePointer` returns `nullptr`.

**R5. Scalars and null.** When a token is applied to a value that is neither
an object nor an array (null, boolean, signed or unsigned integer, real or
string), the result is `nullptr`. This holds at the root
(`Json::Value(5).resolvePointer("/0")`, `Json::Value(5u).resolvePointer("/0")`,
`Json::Value().resolvePointer("/")`) and deeper in a document. For a
well-formed pointer, `resolvePointer` never throws.

**R6. Malformed pointers.** `resolvePointer` throws `Json::LogicError` in two
cases. If the pointer is not empty and its first character is not `/` (for
example `a`, `#/a`, ` /a`, `0`), `what()` is exactly:

```
in Json::Value::resolvePointer(): pointer must be empty or start with '/'
```

If any `~` in the pointer is not immediately followed by `0` or `1`
(for example `/~2`, `/~a`, `/~~0`, `/~/x`, or a `~` at the very end as in
`/a~`), `what()` is exactly:

```
in Json::Value::resolvePointer(): '~' must be followed by '0' or '1'
```

A NUL is an ordinary character for both checks: a pointer whose first
character is NUL does not start with `/`, and a `~` after a NUL is checked
like any other. The leading `/` is checked first, so `a~2` gives the first
message. The whole pointer is checked before any
lookup starts, so these errors are thrown whatever the type or contents of
the value: `Json::Value().resolvePointer("/missing/~2")` and
`Json::Value().resolvePointer("x")` both throw, even though the first token
of `/missing/~2` does not resolve.

## Constraints

- All existing behaviour and all existing tests keep working; do not change
  existing public signatures.
- Build and run the suite from `/app` with
  `cmake --build build && ctest --test-dir build --output-on-failure`.
- Use only the C++ standard library (the library builds as C++11). No new
  dependencies and no new source files.
- Documentation, changelog and amalgamation updates are not required.
