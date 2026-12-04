# Write doubles in their shortest round-trip form by default

## Context

The JsonCpp repository (version 1.9.8) is checked out at `/app`. The library
source is in `/app/src/lib_json` and the public headers are in
`/app/include/json`. Everything named below is available through
`#include <json/json.h>`, in namespace `Json`.

## Why

By default JsonCpp writes every double with 17 significant digits, so `0.1`
comes out as `0.10000000000000001` and `1.1` as `1.1000000000000001`. The extra
digits carry no information (the shorter text reads back as the same double),
they make documents larger, and they surprise users who compare output with
what they put in.

## What to build

Make the default text of a double the shortest decimal that reads back as the
same double. This applies to `StreamWriterBuilder` with default settings,
`Value::asString()`, `Value::toStyledString()`, `operator<<`, the one-argument
`valueToString(double)` and the deprecated writers. Setting the
`StreamWriterBuilder` key `"precision"`, or passing a precision to
`valueToString`, keeps today's fixed number of digits.

```cpp
#include <json/json.h>

Json::Value v(0.1);
Json::StreamWriterBuilder builder;
Json::writeString(builder, v);   // "0.1"  (today: "0.10000000000000001")
v.asString();                    // "0.1"
Json::valueToString(1e-5);       // "1e-05"
builder["precision"] = 17;
Json::writeString(builder, v);   // "0.10000000000000001", as today
```

## Requirements

**R1. Shortest round-trip digits.** A `StreamWriterBuilder` with default
settings (`Json::writeString(builder, value)`) writes a finite double rounded to
the smallest number of significant digits `p`, with `1 <= p <= 17`, for which
the rounded decimal reads back as exactly the same double. "Rounded to `p`
significant digits" means the decimal with `p` significant digits that is
nearest to the double's exact binary value. "Reads back" means that parsing
the text, for example with a `Json::CharReaderBuilder` with default settings,
gives a double equal to the original. Zeros after the last non-zero
significant digit are not written. Examples:

| value | text |
|---|---|
| `0.1` | `0.1` |
| `1.1` | `1.1` |
| `-1.1` | `-1.1` |
| `0.1 + 0.2` | `0.30000000000000004` |
| `1.0 / 3` | `0.3333333333333333` |
| `2.0 / 3` | `0.6666666666666666` |
| `1234.56789` | `1234.56789` |
| `1.0000000000000002` | `1.0000000000000002` |

**R2. Notation.** Let `X` be the decimal exponent of the rounded value: the
power of ten of its first significant digit (`1234.5` has `X = 3`, `0.00012`
has `X = -4`).

- If `-4 <= X <= 16`, the number is written in fixed notation: the integer
  digits (`0` when `X < 0`), then `.`, then the remaining significant digits.
  Positions between the last significant digit and the decimal point are
  written as `0`. When no digit follows the decimal point, `.0` is appended.
- Otherwise it is written in exponent notation: the first significant digit,
  then `.` and the remaining significant digits if there are any, then `e`,
  the sign of the exponent (`+` or `-`), and the exponent with at least two
  digits.
- Negative values, negative zero included, start with `-`.

| value | text |
|---|---|
| `100.0` | `100.0` |
| `0.0` | `0.0` |
| `-0.0` | `-0.0` |
| `0.0001` | `0.0001` |
| `1e16` | `10000000000000000.0` |
| `72057594037927936.0` (2^56) | `72057594037927940.0` |
| `1e-5` | `1e-05` |
| `-2.5e-5` | `-2.5e-05` |
| `1e17` | `1e+17` |
| `123456789012345678.0` | `1.2345678901234568e+17` |
| `9223372036854775808.0` (2^63) | `9.223372036854776e+18` |
| `1e23` | `1e+23` |
| `std::numeric_limits<double>::denorm_min()` | `5e-324` |
| `std::numeric_limits<double>::max()` | `1.7976931348623157e+308` |

NaN and infinities are written as they are today (`null`, `1e+9999`,
`-1e+9999`, or `NaN`, `Infinity`, `-Infinity` with `"useSpecialFloats"`).

**R3. Same form for conversions.** These produce the R1/R2 text of a double:

- `String Value::asString() const` on a real value:
  `Json::Value(0.1).asString()` returns `"0.1"`.
- A new one-argument overload `String valueToString(double value);`:
  `Json::valueToString(0.1)` returns `"0.1"`, `Json::valueToString(1e-5)`
  returns `"1e-05"`.
- `String Value::toStyledString() const`: `Json::Value(0.1).toStyledString()`
  returns `"0.1\n"`, `Json::Value(1e-5).toStyledString()` returns `"1e-05\n"`.
- `OStream& operator<<(OStream&, const Value&)`: streaming `Json::Value(0.1)`
  writes `0.1`. A precision set on the stream does not change the text:
  `out << std::setprecision(3) << Json::Value(1.0 / 3)` writes
  `0.3333333333333333`.

**R4. Same form for the deprecated writers.** `FastWriter::write`,
`StyledWriter::write` and `StyledStreamWriter::write` write doubles in the
R1/R2 form. For an array value holding `0.1`, `1e-5` and `100.0`:

- `Json::FastWriter().write(root)` returns `"[0.1,1e-05,100.0]\n"`;
- `Json::StyledWriter().write(root)` returns `"[ 0.1, 1e-05, 100.0 ]\n"`;
- `Json::StyledStreamWriter().write(out, root)` writes
  `"[ 0.1, 1e-05, 100.0 ]\n"` to `out`.

**R5. No default precision.** `static void StreamWriterBuilder::setDefaults(Json::Value* settings)`
no longer adds a `"precision"` key. The settings it fills, and the `settings_`
of a newly constructed `StreamWriterBuilder`, have no `"precision"` member
(`settings.isMember("precision")` is `false`). All other defaults are
unchanged. When `"precision"` is absent or null (for example after
`builder["precision"] = Json::Value();`), finite doubles are written in the
R1/R2 form whatever `"precisionType"` and `"useSpecialFloats"` say: with
`builder["precisionType"] = "decimal"` and no `"precision"`, `0.1` is written
`0.1`, `1e-5` is written `1e-05` and `1234.56789` is written `1234.56789`;
with `builder["useSpecialFloats"] = true` and no `"precision"`, `1.1` is
written `1.1` and `1234.5` is written `1234.5`. A `"precisionType"` that is
missing (removed from `settings_`), null, or other than exactly
`"significant"` or `"decimal"` (for example `""`, `"Decimal"` or `"invalid"`)
is still rejected as it is today (`Json::writeString(builder, value)` throws).

**R6. Explicit precision keeps fixed digits.** When `"precision"` holds a
non-negative integer, including `0` and `17`, whether it is stored as a signed
integer, an unsigned integer (`Json::Value(17u)`) or a real with an integral
value (`Json::Value(17.0)`), `StreamWriterBuilder` writes
doubles exactly as it does today: that many significant digits with
`"precisionType"` `"significant"`, or that many decimal places with trailing
zeros removed with `"decimal"`, and values above 17 count as 17 for both types.
A negative `"precision"` such as `-1`, or a string such as `"17"`, is still
rejected as it is today: `Json::writeString(builder, value)` throws
`Json::LogicError`. The existing overload
`valueToString(double, unsigned int, PrecisionType)` keeps its output too,
with no limit of 17 on the precision for either precision type. Its precision
argument no longer has a default value; the precision type still defaults to
`PrecisionType::significantDigits`. Examples:

| call | text |
|---|---|
| `"precision"` 17, value `0.1` | `0.10000000000000001` |
| `"precision"` 40, value `0.1` | `0.10000000000000001` |
| `"precision"` 0, value `1.1` | `1.0` |
| `"precision"` 3, value `1.0 / 3` | `0.333` |
| `"precision"` 2, `"precisionType"` `"decimal"`, value `2.0 / 3` | `0.67` |
| `"precision"` 40, `"precisionType"` `"decimal"`, value `0.1` | `0.10000000000000001` |
| `Json::valueToString(0.1, 17)` | `0.10000000000000001` |
| `Json::valueToString(0.1, 20)` | `0.10000000000000000555` |
| `Json::valueToString(0.1, 25)` | `0.1000000000000000055511151` |
| `Json::valueToString(0.1, 25, Json::PrecisionType::decimalPlaces)` | `0.1000000000000000055511151` |
| `Json::valueToString(1.1, 0)` | `1.0` |
| `Json::valueToString(1.0 / 3, 3, Json::PrecisionType::significantDigits)` | `0.333` |
| `Json::valueToString(2.0 / 3, 2, Json::PrecisionType::decimalPlaces)` | `0.67` |
| `Json::valueToString(123.456, 1, Json::PrecisionType::decimalPlaces)` | `123.5` |

## Constraints

- Build and run the suite from `/app` with
  `cmake --build build && ctest --test-dir build --output-on-failure`.
- Existing behaviour not named above must keep working, and existing tests
  must keep passing, except the assertions that check the old 17-digit text of
  a double: `ValueTest/integers` (`9.2233720368547758e+18`) and
  `ValueTest/nonIntegers` (`1.2345678901234001`) assert the behaviour this task
  changes.
- Use the C++ standard library only (the library builds as C++11); add no
  dependencies and no new source files.
- Documentation and changelog updates are not required.
