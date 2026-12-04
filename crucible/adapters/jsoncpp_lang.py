"""C++ source knowledge for the jsoncpp adapter: masking comments and
literals, the scopes each line sits in, test names, and the names a source
defines or a test uses. Regular expressions and brace counting, no compiler:
good enough for jsoncpp's clang-formatted code, and every caller tolerates a
name too many better than a crash."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# Comments, string and character literals (raw strings too) and macro
# definitions. test.sh's harness has the same expression: keep them equal
# (tests_crucible/test_jsoncpp_verifier.py compares them).
CODE = re.compile(
    r'R"(?P<d>[^()\\\s]{0,16})\(.*?\)(?P=d)"'
    r'|"(?:\\.|[^"\\\n])*"'
    r"|'(?:\\.|[^'\\\n])*'"
    r"|//[^\n]*"
    r"|/\*.*?\*/"
    r"|^[ \t]*#[ \t]*define\b(?:\\\n|[^\n])*",
    re.S | re.M,
)
FIXTURE = re.compile(r"\bJSONTEST_FIXTURE_LOCAL\s*\(\s*(\w+)\s*,\s*(\w+)\s*\)")

KEYWORDS = frozenset(
    """alignas alignof and asm auto bool break case catch char class const
    constexpr const_cast continue decltype default delete do double
    dynamic_cast else enum explicit extern false float for friend goto if
    inline int long mutable namespace new noexcept not nullptr operator or
    private protected public register reinterpret_cast return short signed
    sizeof static static_assert static_cast struct switch template this
    throw true try typedef typeid typename union unsigned using virtual void
    volatile while override final defined""".split()
)
CONTROL = ("if", "for", "while", "switch", "catch", "do", "else", "try", "return")


def blank(text: str) -> str:
    """`text` with comments, literals and #define lines turned into spaces;
    newlines stay, so offsets and line numbers are unchanged."""
    return CODE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def mask(text: str) -> str:
    """blank(), plus every preprocessor line and the #else/#elif branches of
    a conditional, so braces count as in the first branch."""
    out, skip = [], []  # skip: per open #if, True while in a later branch
    for line in blank(text).split("\n"):
        d = re.match(r"\s*#\s*(\w+)", line)
        if d:
            word = d.group(1)
            if word.startswith("if"):
                skip.append(False)
            elif word in ("else", "elif") and skip:
                skip[-1] = True
            elif word == "endif" and skip:
                skip.pop()
            out.append(" " * len(line))
        else:
            out.append(" " * len(line) if any(skip) else line)
    return "\n".join(out)


def test_names(source: str) -> list[str]:
    """The test names (second JSONTEST_FIXTURE_LOCAL argument) a file defines."""
    return [name for _, name in FIXTURE.findall(blank(source))]


def fixture_tests(source: str) -> list[str]:
    """`Fixture/name` of each test, as jsoncpp_test reports it."""
    return [f"{a}/{b}" for a, b in FIXTURE.findall(blank(source))]


# --- scopes -------------------------------------------------------------------


@dataclass
class Scope:
    kind: str  # namespace | type | function | block
    name: str  # "Json", "Value", "Value::isMember", ""


_ACCESS = re.compile(r"^(?:(?:public|private|protected)\s*:\s*)+")
_TYPE = re.compile(
    r"^(?:template\s*<.*?>\s*)?(?:class|struct|union|enum)\b(?:\s+class)?"
    r"(?:\s+JSON_API)?\s+([A-Za-z_]\w*)"
)
_FUNC = re.compile(r"((?:[A-Za-z_]\w*::)*(?:operator\s*[^\s(]+|~?[A-Za-z_]\w*))\s*\(")


def classify(head: str) -> Scope:
    """What the text before a `{` opens."""
    head = _ACCESS.sub("", " ".join(head.split()))
    if re.match(r"(?:inline\s+)?namespace\b|extern\b(?!.*\()", head):
        return Scope("namespace", head.split()[-1] if "namespace" in head else "")
    if m := _TYPE.match(head):
        return Scope("type", m.group(1))
    pre = head.split("(")[0]
    first = pre.split()
    initializer = "operator" not in pre and re.search(r"(?<![=!<>])=(?!=)", pre)
    if "(" in head and first and first[0] not in CONTROL and not initializer:
        if m := _FUNC.search(head):
            return Scope("function", m.group(1))
    return Scope("block", "")


def line_scopes(text: str) -> list[list[Scope]]:
    """For each line (index 0 is line 1), the scopes open at any point of it,
    outermost first. The lines of a multi-line head (a signature, an
    initializer list) belong to the scope its `{` opens."""
    code = mask(text)
    lines: list[list[Scope]] = [[] for _ in code.split("\n")]
    stack: list[Scope] = []
    head: list[str] = []
    head_line: int | None = None  # where the text before the next `{` began
    line = 0
    for ch in code:
        if ch == "\n":
            line += 1
            lines[line] = list(stack)
            head.append(" ")
            continue
        if ch == "{":
            scope = classify("".join(head))
            stack.append(scope)
            for n in range(head_line if head_line is not None else line, line + 1):
                lines[n].append(scope)
            head, head_line = [], None
        elif ch in "};":
            if ch == "}" and stack:
                stack.pop()
            head, head_line = [], None
        else:
            if head_line is None and not ch.isspace():
                head_line = line
            head.append(ch)
    return lines


_DECL = re.compile(r"((?:[A-Za-z_]\w*::)*~?[A-Za-z_]\w*)\s*(?:\(|=[^=]|;|\[|\{|:(?!:))")


def declared_name(code_line: str) -> str | None:
    """The name one masked line declares: before its first `(`, else before
    `=`, `;`, `[` or `{`."""
    s = _ACCESS.sub("", code_line.strip())
    if not s or s.startswith(("return", "}", "{", "namespace", "template")):
        return None
    m = _FUNC.search(s) or _DECL.search(s)
    if not m:
        return None
    name = m.group(1)
    return None if name.split("::")[-1] in KEYWORDS else name


def symbol_at(scopes: list[Scope], code_line: str) -> str | None:
    """The top-level definition a line belongs to: a function's qualified
    name, `Class::member` for a line of a class body, or the name a line at
    namespace level declares."""
    outer = [s for s in scopes if s.kind != "namespace"]
    if not outer:
        return declared_name(code_line)
    types = []
    for s in outer:
        if s.kind == "type":
            types.append(s.name)
            continue
        if s.kind == "function":
            return "::".join([*types, s.name])
        break
    if not types:
        return None
    opens_type = _TYPE.match(_ACCESS.sub("", code_line.strip()))
    member = None if len(types) < len(outer) or opens_type else declared_name(code_line)
    return "::".join([*types, member]) if member else "::".join(types)


# --- applying a patch in memory -------------------------------------------------

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def split_patch(patch: str) -> dict[str, tuple[bool, list[str]]]:
    """{path: (is_new_file, hunk lines including @@ headers)} of a unified diff."""
    files: dict[str, tuple[bool, list[str]]] = {}
    old = ""
    cur: list[str] | None = None
    left = right = 0
    for line in patch.splitlines():
        if (left > 0 or right > 0) and cur is not None:
            cur.append(line)
            c = line[:1]
            if c == "-":
                left -= 1
            elif c == "+":
                right -= 1
            elif c != "\\":
                left -= 1
                right -= 1
            continue
        if line.startswith("--- "):
            old = line[4:].split("\t")[0]
        elif line.startswith("+++ "):
            new = line[4:].split("\t")[0]
            path = re.sub(r"^[ab]/", "", old if new == "/dev/null" else new)
            cur = []
            files[path] = (old == "/dev/null", cur)
        elif (m := _HUNK.match(line)) and cur is not None:
            cur.append(line)
            left, right = int(m.group(2) or 1), int(m.group(4) or 1)
    return files


def apply_file(base: str, hunks: list[str]) -> str:
    """`base` with one file's hunks applied (exact context, as git wrote it)."""
    src = base.splitlines(keepends=True)
    out: list[str] = []
    pos = 0
    last = ""
    for line in hunks:
        if m := _HUNK.match(line):
            start = int(m.group(1)) - (0 if m.group(2) == "0" else 1)
            out.extend(src[pos:start])
            pos = start
        elif line.startswith("\\"):
            # "\ No newline at end of file" after an added line: drop its newline
            if last == "+" and out[-1].endswith("\n"):
                out[-1] = out[-1][:-1]
        elif line.startswith("+"):
            out.append(line[1:] + "\n")
        elif line.startswith("-"):
            pos += 1
        else:
            out.append(src[pos] if pos < len(src) else line[1:] + "\n")
            pos += 1
        last = line[:1]
    out.extend(src[pos:])
    return "".join(out)


# --- names --------------------------------------------------------------------

_SETTING = re.compile(r'"([a-z][A-Za-z0-9]*[A-Z0-9_][A-Za-z0-9_]*)"')
_MACRO = re.compile(r"^\s*#\s*define\s+([A-Za-z_]\w*)", re.M)
_ENUM = re.compile(r"\benum\b(?:\s+class)?\s*\w*\s*(?::\s*[\w:]+\s*)?\{([^}]*)\}")


def defined_names(texts: list[str]) -> set[str]:
    """Names some source defines or calls: types, aliases, enumerators,
    macros, every identifier followed by `(` (declared, defined or called,
    which includes standard-library members the library uses) and
    identifier-like string keys (builder settings)."""
    names: set[str] = set()
    for text in texts:
        names |= set(_SETTING.findall(text)) | set(_MACRO.findall(text))
        code = blank(text)
        names |= set(
            re.findall(
                r"\b(?:class|struct|union|enum)\s+(?:class\s+)?(?:JSON_API\s+)?([A-Za-z_]\w*)",
                code,
            )
        )
        names |= set(re.findall(r"\busing\s+([A-Za-z_]\w*)\s*=", code))
        names |= set(re.findall(r"\btypedef\b[^;{]*?\b([A-Za-z_]\w*)\s*;", code))
        names |= set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", code))
        for body in _ENUM.findall(code):
            names |= {
                m.group(1)
                for item in body.split(",")
                if (m := re.match(r"\s*([A-Za-z_]\w*)", item))
            }
    return names - KEYWORDS


_STATIC = re.compile(
    r"^[ \t]*static\b[^;=(]*?\b([A-Za-z_]\w*)\s*(?:=(?!=)|;|\[|\{)", re.M
)


def declared_names(header: str) -> set[str]:
    """Static data a public header declares (no `(` after the name):
    constants such as `Value::maxUInt` and references such as
    `Value::nullRef`. Not data members (`value_`), locals of inline code or
    other words, which a test could otherwise name without the instruction
    mentioning them."""
    names = set(_STATIC.findall(blank(header)))
    return {n for n in names - KEYWORDS if not n.endswith("_")}


# Members of standard types that tests call; not names of the library.
STD_MEMBERS = frozenset(
    """c_str str size length empty substr data begin end cbegin cend front back
    push_back pop_back emplace_back first second get reset release what find
    rfind count at clear insert erase compare rdbuf good fail eof bad swap
    reserve resize assign""".split()
)


def names_used(source: str) -> set[str]:
    """Public library names a test uses: every part of a `Json::` qualified
    name, and member functions it calls (minus common standard-library
    members)."""
    code = blank(source)
    names: set[str] = set()
    for chain in re.findall(r"\bJson::((?:[A-Za-z_]\w*::)*[A-Za-z_]\w*)", code):
        names |= set(chain.split("::"))
    names |= set(re.findall(r"(?:\.|->)\s*([A-Za-z_]\w*)\s*\(", code)) - STD_MEMBERS
    return {n for n in names if not n.startswith("_") and n not in KEYWORDS}


_PRIVATE = (
    re.compile(r"^\s*static\s+(?:inline\s+)?[\w:<>,\s*&]*?\b([A-Za-z_]\w*)\s*\("),
    re.compile(r"^\s*[\w:<>,\s*&]+?\b([A-Za-z_]\w*_)\s*(?:=[^=]|;|\{|:\s*\d)"),
)


def private_names(line: str) -> list[str]:
    """Internal names one added source line defines: a file-local `static`
    function, or a data member named with jsoncpp's trailing underscore."""
    code = blank(line)
    return [
        m.group(1)
        for rx in _PRIVATE
        if (m := rx.search(code)) and m.group(1) not in KEYWORDS
    ]


# C++ and C standard headers; anything else in <...> is a third-party
# dependency (POSIX and system headers included: the library stays portable).
STD_HEADERS = frozenset(
    """algorithm any array atomic bitset cassert cctype cerrno cfloat
    charconv chrono cinttypes climits clocale cmath codecvt complex
    condition_variable csetjmp csignal cstdarg cstddef cstdint cstdio
    cstdlib cstring ctime cuchar cwchar cwctype deque exception forward_list
    fstream functional initializer_list iomanip ios iosfwd iostream istream
    iterator limits list locale map memory mutex new numeric optional
    ostream queue random ratio regex scoped_allocator set sstream stack
    stdexcept streambuf string string_view system_error thread tuple
    type_traits typeindex typeinfo unordered_map unordered_set utility
    valarray variant vector assert.h ctype.h errno.h float.h inttypes.h
    limits.h locale.h math.h setjmp.h signal.h stdarg.h stddef.h stdint.h
    stdio.h stdlib.h string.h time.h wchar.h wctype.h""".split()
)


def foreign_includes(line: str) -> list[str]:
    """`#include <x>` of a header that is neither standard nor jsoncpp's own
    (`json/...`). Quoted includes are the project's local headers."""
    m = re.match(r"\s*#\s*include\s*<([^>]+)>", line)
    if not m:
        return []
    header = m.group(1).strip()
    return [] if header in STD_HEADERS or header.startswith("json/") else [header]


# Network, process and shell calls a reference patch or a hidden test must
# not contain (scope gate, matched case-insensitively).
FORBIDDEN_CALLS = (
    r"\b(system|popen|fork|vfork|execl\w*|execv\w*|posix_spawn\w*|socket|connect"
    r"|getaddrinfo|gethostbyname|dlopen|ptrace|kill)\s*\("
    r"|#\s*include\s*<(sys/socket\.h|netinet/|arpa/|netdb\.h|unistd\.h|spawn\.h"
    r"|dlfcn\.h|sys/ptrace\.h|curl/)"
)


def ere_escape(text: str) -> str:
    """Escape POSIX ERE metacharacters only (spaces stay literal)."""
    return re.sub(r"([.\[\](){}*+?|^$\\])", r"\\\1", text)


def novelty_probe(name: str) -> str | None:
    """One ERE that finds a new name in source text, or None when it is too
    short to search without false hits."""
    n = name.strip()
    ident = r"[A-Za-z_][A-Za-z0-9_]*"
    if re.fullmatch(rf"{ident}(::{ident})+", n):  # Value::removeIf: the member
        n = n.split("::")[-1]
    if re.fullmatch(r"--?[A-Za-z][\w-]*", n):
        return ere_escape(n) + r"\b"
    if re.fullmatch(ident, n):
        return rf"\b{ere_escape(n)}\b" if len(n) >= 4 else None
    return ere_escape(n) if n else None


def stem(file_name: str) -> str:
    return Path(file_name).name.removesuffix(".cpp")
