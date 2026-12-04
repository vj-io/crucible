# Compare Json::Value numbers by value across int, uint and real

## Context

The repository is checked out at `/app` (JsonCpp 1.9.8). The library source
is in `/app/src/lib_json` and its public headers are in `/app/include/json`.

## Why

A `Json::Value` holds a number as one of three types: `Json::intValue`,
`Json::uintValue` or `Json::realValue`. Today the comparison operators look
at the type first, so `Json::Value(1) == Json::Value(1.0)` is false and
`Json::Value(1u) < Json::Value(0.5)` is true. The reader picks the type from
how a number is spelled (`1` is an integer, `1.0` is a double, integers above
the `Int64` range are unsigned), so a parsed document compared with an
expected `Json::Value` fails over spelling rather than content.

## What to build

Change the comparison of `Json::Value` (`operator==`, `operator!=`,
`operator<`, `operator<=`, `operator>`, `operator>=` and
`int Value::compare(const Value& other) const`, all available through
`#include <json/json.h>`) so that numbers compare by their exact
mathematical value, whatever their types. In this document a **number** is a
`Json::Value` whose `type()` is `Json::intValue`, `Json::uintValue` or
`Json::realValue`; booleans and null are not numbers. Nothing else changes:
`type()` still reports the type a Value was built or parsed with, the
`is...()`/`as...()` accessors and the writers behave as before, and
comparisons that involve no number, directly or inside an array or object,
are unchanged.

```cpp
#include <json/json.h>
#include <set>

Json::Value a(1), b(1u), c(1.0);
bool same = (a == b) && (b == c);                  // true
bool less = Json::Value(-1) < Json::Value(0u);     // true
bool more = Json::Value(2u) > Json::Value(1.5);    // true
int cmp = Json::Value(1).compare(Json::Value(1.0)); // 0
bool kept = c.type() == Json::realValue;           // true: types are unchanged
std::set<Json::Value> keys{a, b, c};               // keys.size() == 1
```

## Requirements

**R1. Numbers are equal by value.** For two numbers, `a == b` returns `true`
exactly when both hold the same mathematical number, whatever their types,
and `a != b` returns the opposite. The comparison is exact: an integer is
never rounded to a double and a double is never truncated to an integer. For
example `Json::Value(Json::Int64(9007199254740993))` is not equal to
`Json::Value(9007199254740992.0)`, `Json::Value(Json::Value::maxInt64)` is not
equal to `Json::Value(9223372036854775808.0)`,
`Json::Value(Json::Value::maxUInt64)` is not equal to
`Json::Value(18446744073709551616.0)`, and `Json::Value(Json::Int64(-1))` is
not equal to `Json::Value(Json::Value::maxUInt64)`; while
`Json::Value(Json::UInt64(9223372036854775808ULL))` equals
`Json::Value(9223372036854775808.0)` and `Json::Value(Json::Value::minInt64)`
equals `Json::Value(-9223372036854775808.0)`. Zero of any type (`0`, `0u`,
`0.0`) equals `-0.0`. A number is
never equal to a Value of any other type (null, boolean, string, array or
object): `Json::Value(1) != Json::Value(true)`,
`Json::Value(0.0) != Json::Value(false)`, `Json::Value(0) != Json::Value()`
and `Json::Value(1) != Json::Value("1")`.

**R2. Numbers are ordered by value.** For two numbers, `a < b` returns `true`
exactly when the number in `a` is smaller than the number in `b`, whatever
their types, using exact values as in R1 (so
`Json::Value(9007199254740992.0) < Json::Value(Json::Int64(9007199254740993))`
and `Json::Value(Json::Value::maxUInt64) < Json::Value(18446744073709551616.0)`
are true). `a > b` is `b < a`, `a <= b` is `!(b < a)` and `a >= b` is
`!(a < b)`, also when a NaN is on either side: there `<` is false both ways
(R5), so `a <= b` and `a >= b` are `true`. Positive infinity is greater than every finite number and negative
infinity is less than every finite number. Two numbers that are equal under
R1 are neither less nor greater than each other, so a
`std::set<Json::Value>` holds `Json::Value(1)`, `Json::Value(1u)` and
`Json::Value(1.0)` as one key. When only one side is a number, Values are
ordered by type exactly as before: null < numbers < strings < booleans <
arrays < objects (for example a null Value is less than a Value holding
negative infinity, `Json::Value(1e300) < Json::Value("")` and
`Json::Value(2) < Json::Value(true)`).

**R3. `compare()` agrees with the operators.** For two numbers that are not
NaN, `a.compare(b)` returns `-1` when the number in `a` is smaller, `0` when
the numbers are equal and `1` when it is greater, whatever their types:
`Json::Value(1).compare(Json::Value(1.0))` is `0`,
`Json::Value(1.5).compare(Json::Value(2u))` is `-1` and
`Json::Value(2).compare(Json::Value(1u))` is `1`. When only one side is a
number, `compare()` follows the type order of R2:
`Json::Value(3).compare(Json::Value(true))` is `-1`.

**R4. Arrays, objects and parsed documents.** Arrays and objects compare their
elements and member values with R1 to R3. Their structural rules are
unchanged: two arrays or objects are equal when they have the same entries
(the same indices or member names) with equal values; otherwise the one with
fewer entries is less, and between equal-sized ones entries are compared in
order (by array index, or by member name and then member value) and the first
entry that differs decides. A NaN entry is equal to nothing (R5), so an
array or object holding one is not equal to any array or object, not even to
itself or to one holding NaN in the same place. `compare()` on arrays and objects returns `0`
when they are equal, `-1` when the first is less and `1` when it is greater.
As a result, documents read
with `Json::CharReaderBuilder` (for example through `Json::parseFromStream`)
that differ only in how their numbers are written compare equal to each other,
and equal to a Value built in code with other numeric types:

- `{"a": 1, "b": [0, 3, -2], "c": {"d": 4}}` equals
  `{"a": 1.0, "b": [-0.0, 3e0, -2.0], "c": {"d": 4.0}}`, and both equal a
  Value built with `root["a"] = 1u`, `root["b"]` holding `0u`, `3.0` and
  `Json::Int64(-2)`, and `root["c"]["d"] = Json::UInt64(4)`;
- `[[7]]` equals `[[7.0]]`, and `[9223372036854775808]` equals
  `[9223372036854775808.0]`;
- `[1.5] < [2]`, `{"k": 1.5} < {"k": 2}`, `[2.0, 0.5] < [2, 1]`,
  `[[3.5]] < [[4]]` and `[5.0] < [1, 1]`.

Exactness carries over from R1: the reader stores `9007199254740993` as an
integer and `9007199254740993.0` as the nearest double (9007199254740992), so
`[9007199254740993]` is not equal to `[9007199254740993.0]`; likewise
`[18446744073709551615]` (an unsigned integer) is not equal to
`[18446744073709551616]` (read as the double 2^64). `{"a": 1}` is not equal to
`{"a": true}` or to `{"a": "1"}`.

**R5. NaN is unordered.** A `Json::realValue` holding NaN (any NaN, whatever
its sign bit or payload) is not equal to any Value, including itself and
another NaN: `==` returns `false` and `!=` returns `true`.
Between a NaN and any number (another NaN, a finite number or an infinity),
`<` and `>` return `false` in both directions. Against a Value that is not a
number, a NaN is ordered by type like any other number: with
`Json::Value nan(std::numeric_limits<double>::quiet_NaN())`,
`Json::Value() < nan`, `nan < Json::Value("")` and
`nan < Json::Value(false)` are `true`.

## Constraints

- Existing behaviour and tests must keep working, with one intended
  exception: the existing test `ValueTest/compareType` asserts the old
  type-first order `Json::Value(1) < Json::Value(1u) < Json::Value(1.0)`, which
  this change replaces. Every other existing test must still pass.
- Build and run the suite from `/app` with
  `cmake --build build && ctest --test-dir build --output-on-failure`.
- Use the C++ standard library only (C++11, as the library is built); add no
  dependencies and no new source files.
- Documentation and changelog updates are not required.
