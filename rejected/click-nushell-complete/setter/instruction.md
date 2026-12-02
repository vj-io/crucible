# Add Nushell shell completion

## Context

The Click repository is checked out at `/app` (version 8.5.1). The package
source is in `/app/src/click`. The test suite runs with `python -m pytest`
from `/app`.

## Why

Click ships shell completion for Bash, Zsh, Fish and PowerShell, but not for
Nushell (`nu`), a widely used cross-platform shell. Nushell users of Click
programs get no tab completion unless they write their own completion class.
Nushell's completion model is structured: an external completer receives the
command-line words as a list ("spans") and returns a list of records, so it
fits naturally with JSON on both sides.

## What to build

A new completion class, `NushellComplete`, importable from
`click.shell_completion` and registered under the shell name `nu`. Like the
other built-in shells it is selected through the program's completion
environment variable, whose name Click already derives from the program name
(for a program called `foo-bar` it is `_FOO_BAR_COMPLETE`): the value
`nu_source` prints a Nushell script to load in the user's config, and the
value `nu_complete` prints the completions. The Nushell script passes the
command-line words to the program as a JSON array in the `COMP_WORDS`
environment variable, and the program answers with a JSON array of records.
The constructor is the one inherited from `ShellComplete`:
`NushellComplete(cli, ctx_args, prog_name, complete_var)`.

```console
$ _FOO_BAR_COMPLETE=nu_source foo-bar | save -f ~/.foo-bar-complete.nu
$ COMP_WORDS='["foo-bar", ""]' _FOO_BAR_COMPLETE=nu_complete foo-bar
[{"value": "a", "type": "plain"}, {"value": "b", "type": "plain", "description": "bee"}]
```

Whitespace between JSON tokens is not significant; only the parsed JSON
values are.

## Requirements

**R1. NushellComplete class.** `click.shell_completion.NushellComplete` is a
class that subclasses `click.shell_completion.ShellComplete`. Its `name`
class attribute is the string `"nu"`.

**R2. Registered as `nu`.** Without any call to `add_completion_class`,
`get_completion_class("nu")` returns `NushellComplete`, so the completion
instructions `nu_source` and `nu_complete` are handled by it.

**R3. Source script.** Running the program with its completion environment
variable set to `nu_source` exits with status 0 and prints a Nushell script.
The script registers a Nushell external completer that, when the first span
is the program name, runs the program with the completion environment
variable set to `nu_complete` and with `COMP_WORDS` set to the spans encoded
as a JSON array by Nushell's `to json` command (not joined into one string).
The printed script contains all of these texts:

- the program name (for example `foo-bar`);
- the program name as a double-quoted Nushell string (for example
  `"foo-bar"`), which the completer compares with the first span;
- the name of the completion environment variable (for example
  `_FOO_BAR_COMPLETE`);
- `nu_complete`;
- `COMP_WORDS`;
- `to json`.

It also contains these Nushell forms (whitespace between the parts may vary,
and the completer closure's parameter holding the spans may have any name;
it is written `$spans` here):

- an assignment `$env.config.completions.external.completer = ...` that
  registers the completer (keeping the closure only in a `let` variable does
  not register it);
- the assignment `$env.config.completions.external.enable = true`, so that
  Nushell calls external completers; the script never sets `enable` to
  `false`;
- the first span compared with the quoted program name, written
  `($spans | first) == "foo-bar"` or `$spans.0 == "foo-bar"`;
- the program run as an external command, written `^foo-bar` or
  `run-external "foo-bar"`, inside the block taken when that comparison is
  true: in the script text the program run comes after the comparison, with
  no `else` keyword between them;
- `COMP_WORDS` set to all the spans, the program name included: the
  closure's spans parameter itself (not a variable derived from it, for
  example with `drop` or `where`) piped straight into `to json` (any
  `to json` options may follow), written `COMP_WORDS: ($spans | to json ...)`
  in a record or `$env.COMP_WORDS = ($spans | to json ...)`.

It contains no unformatted `%(` placeholder.

**R4. Completion arguments.** `get_completion_args()` reads the environment
variable `COMP_WORDS`, which holds a JSON array of strings: the first element
is the program name as typed (for example `foo-bar` or `./foo-bar`) and the
last element is the word being completed (`""` when nothing has been typed
yet). It returns a `tuple` `(args, incomplete)`:

- `args` is a `list` of every element between the first and the last (empty
  when there is none), including empty strings; the first element is always
  left out, whatever its text (for example `./foo-bar`, or an alias such as
  `fb` that differs from the program name);
- `incomplete` is the last element.

Every element is used exactly as given: it is not split on whitespace, not
stripped (trailing newlines and carriage returns are kept, so `"b\r"` stays
`"b\r"`), backslashes are not removed (`a\ b` and `C:\dir` stay as they are),
`~` is not expanded (`["foo-bar", "~", "~/d"]` gives `(["~"], "~/d")`),
environment variable references are not expanded (`$HOME` and `${HOME}/d`
stay as they are), an option word is not split at `=`
(`["foo-bar", "--opt=1", "--name=va"]` gives `(["--opt=1"], "--name=va")`),
and quotes are not removed, even an opening quote that is not closed
(`["foo-bar", "a b", "c d"]` gives
`(["a b"], "c d")`, `["foo-bar", "", " x "]` gives `([""], " x ")`,
`["foo-bar", "\"a\"", "'b'"]` gives `(["\"a\""], "'b'")` and
`["foo-bar", "a", "\"my fi"]` gives `(["a"], "\"my fi")`). When the array has
fewer than two elements (`[]` or `["foo-bar"]`), it returns the tuple
`([], "")`. The `COMP_CWORD` variable used by other shells is not read, even
when it is set; it may be unset.

**R5. Completion record.** `format_completion(item)` returns a `str` holding
exactly one JSON object. The text contains no newline (`\n`) and no carriage
return (`\r`) characters, even when the value or help contains them. The
object has exactly these keys:

- `"value"`: `str(item.value)`, never its `repr` (for example
  `CompletionItem(3)` gives `"3"`, `CompletionItem(None)` gives `"None"`,
  `CompletionItem(pathlib.PurePosixPath("a/b"))` gives `"a/b"`,
  `CompletionItem(decimal.Decimal("1.5"))` gives `"1.5"`, and a bytes value
  is not decoded: `CompletionItem(b"ab")` gives `"b'ab'"`);
- `"type"`: `item.type` as it is, whatever its text, case kept and an empty
  string kept as `""` (for example `"plain"`, `"file"`, `"dir"` or a custom
  type such as `"custom"` or `"MyType"`);
- `"description"`: `item.help` unchanged (not stripped, so a trailing
  newline such as in `"text\n"` is kept), present only when
  `item.help` is a non-empty string; a help of only spaces, such as `" "`,
  counts as non-empty. When `item.help` is `None` or `""` the key is absent
  (not `null`, not `""`).

Any characters in the value or help, including quotes, backslashes, tabs,
newlines and non-ASCII text, must come back unchanged when the JSON is
parsed: backslashes are not turned into `/`, tabs are not expanded, and a
help of any length is not shortened.

**R6. Completion response.** `complete()` returns a `str` holding a JSON
array of the R5 objects, one per completion, in the order Click produces the
completions: nothing is sorted, nothing is filtered out (completions from a
custom `shell_complete` are kept even when they do not start with the
incomplete word, and empty values and values containing newlines are kept),
there is no limit on the number of completions (hundreds are all kept), and
duplicate completions are kept, adjacent ones included. When there are no completions it is exactly
`[]`, with no trailing newline. Running the program with its completion
environment variable set to `nu_complete` (and `COMP_WORDS` set as in R4)
prints that array followed by exactly one newline, whatever the number of
completions: the output ends with `]` and a single `\n` (with no completions
it is exactly `[]\n`). It exits with status 0.

## Constraints

- Existing behaviour and all existing tests must keep working; run the suite
  with `python -m pytest` from `/app`. The other shells (`bash`, `zsh`,
  `fish`, `powershell`) stay registered and unchanged.
- Standard library only; no new dependencies. An existing test checks that
  `import click` imports no standard-library modules beyond a fixed list, so
  importing `click` must not pull in new ones.
- No documentation or changelog changes are needed.
