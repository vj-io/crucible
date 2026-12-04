# How to write instruction.md

`instruction.md` is the only file the evaluated agent sees. It must be
enough, on its own, for a capable engineer to build the feature and pass
tests they cannot read.

## Structure

1. **Title**: what to add, in a few words.
2. **Context**: where the checkout is, which version, where the library
   source lives. Two or three lines.
3. **Why**: the user problem, in two or three sentences.
4. **What to build**: one paragraph and a short usage example in C++.
5. **Requirements**: numbered `R1`, `R2`, ... Each has a bold short name and
   states one piece of behaviour.
6. **Constraints**: existing behaviour and tests must keep working, how to
   build and run the suite, dependency limits (the C++ standard library
   only), what need not be done (docs, changelog).

## Rules

- State behaviour, not implementation. Name the public API (class, member
  function, parameter and settings-key names, their exact signatures where
  a test calls them, and that they are available through
  `#include <json/json.h>`). Do not name the file to edit, private
  helpers, or an algorithm.
- Be exact wherever a test is exact. If a test compares an error message,
  the instruction gives that message character for character, in a code
  block, and names the exception type. If a test checks a type, say the
  type. If a test compares written JSON text, give the exact text,
  whitespace and line breaks included.
- Say what is rejected as well as what is accepted. Most wrong
  implementations are too permissive.
- Give examples, but never let the examples be the whole specification.
  State the rule; examples illustrate it.
- Every public name a test uses appears in the instruction.
- Nothing from the reference patch appears in the instruction: no code
  lines, no private names.
- One requirement, one idea. If a sentence has "and" joining two behaviours
  that could fail separately, split it.
- Write for a reader who has the repository but has not been in this
  conversation. Define any term the repository does not already use.
- No "should". Use "is", "returns", "throws", "must".
