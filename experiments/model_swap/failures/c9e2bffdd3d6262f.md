### G11 leak (must)

Metrics: {
 "max_chars": 30,
 "private_names": 0,
 "shared_lines": 1,
 "source_paths_named": 0
}

Details:

```json
{
 "private_names": [],
 "shared_lines": [
  "echo(line, file=file, err=err, color=color)"
 ],
 "source_paths_named": []
}
```

### G8 breaker (should)

Metrics: {
 "caught": 6,
 "highest_wrong_reward": 1.0,
 "min_patches": 8,
 "patches": 24,
 "survivors": 18,
 "valid": 24
}

Survivors (each is a complete wrong implementation):

- `r1_bytes_cells_decoded` (violates R1, reward 1.0): bytes and bytearray cells are decoded as UTF-8 instead of being converted with str(), so b'x' prints as x rather than b'x'

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..6519a49 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,111 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return [
+            ""
+            if cell is None
+            else cell.decode("utf-8", "replace")
+            if isinstance(cell, (bytes, bytearray))
+  
... (truncated)
```

- `r1_empty_columns_dropped` (violates R1, reward 1.0): Columns whose cells are all empty are dropped together with their two-space gaps instead of being kept at width 0, so a middle empty column disappears

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..29378ed 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,106 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(heade
... (truncated)
```

- `r1_falsy_cells_empty` (violates R1, reward 1.0): Cells are tested for truthiness instead of None, so 0, False and other falsy values print as empty cells instead of str(cell)

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..c308c7c 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,104 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return [str(cell) if cell else "" for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(headers)
+
+ 
... (truncated)
```

- `r1_header_none_as_text` (violates R1, reward 1.0): Header cells are converted with plain str(), so a None header cell prints as 'None' instead of an empty cell

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..7d4568e 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,104 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else [str(cell) for
... (truncated)
```

- `r1_header_width_counts_ansi` (violates R1, reward 1.0): Header cells are measured with len() instead of their visible width, so a styled header makes its column wider by the length of its ANSI codes

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..58f0f41 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,106 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(heade
... (truncated)
```

- `r1_numeric_columns_right_aligned` (violates R1, reward 1.0): Body columns whose cells are all int or float values are right-aligned instead of left-aligned, so the instruction's own example with counts 3 and 12345 prints misaligned

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..1fb908c 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,110 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    raw = [list(row) for row in rows]
+    body = [to_cells(row) for row in raw]
+    head = None 
... (truncated)
```

- `r1_rows_must_be_list_or_tuple` (violates R1, reward 1.0): Rows and headers that are not a list or tuple raise TypeError, rejecting other sequences such as str, range or custom Sequence types that the instruction accepts

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..b26fd35 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,107 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        if not isinstance(row, (list, tuple)):
+            raise TypeError(f"Expected a list or tuple of cells, got {row!r}.")
+
+        return ["" if cell is None el
... (truncated)
```

- `r1_rstrip_all_whitespace` (violates R1, reward 1.0): Lines are stripped with rstrip() instead of removing only trailing spaces, so a trailing tab or other whitespace inside the last cell is also removed

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..3e1291e 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,104 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(heade
... (truncated)
```

- `r1_wide_chars_count_double` (violates R1, reward 1.0): Visible width counts East Asian wide and fullwidth characters as 2 instead of counting characters, so columns with CJK text are padded and narrowed by display cells

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..703c4f5 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,112 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    import unicodedata
+
+    def term_len(value: str) -> int:
+        return sum(
+            2 if unicodedata.east_asian_width(char) in "WF" else 1
+            for char in strip_ansi(value)
+        )
+
+    def to_cells(r
... (truncated)
```

- `r2_empty_headers_ignored` (violates R2, reward 1.0): headers is tested for truthiness instead of None, so headers=() writes no header and rule lines and rows are checked against the first row instead

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..47c30a4 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,104 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = to_cells(headers) if headers else None
+
+ 
... (truncated)
```

- `r2_rule_skips_empty_runs` (violates R2, reward 1.0): The rule line skips zero-width columns, so a middle all-empty column loses its run and gap and the rule no longer lines up with the header and rows

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..d7f270e 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,104 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(heade
... (truncated)
```

- `r3_extra_cells_allowed_with_headers` (violates R3, reward 1.0): When headers are given only rows with too few cells are rejected; rows with more cells than headers are accepted and their extra cells silently dropped

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..4837e86 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,104 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(heade
... (truncated)
```

- `r4_zero_max_width_ignored` (violates R4, reward 1.0): max_width is tested for truthiness instead of None, so max_width=0 is treated as no limit and the table is not narrowed

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..4863a9b 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,104 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(heade
... (truncated)
```

- `r5_truncated_text_rstripped` (violates R5, reward 1.0): Truncated text has trailing whitespace removed before the '...', so a cut that ends in a space yields fewer than (column width - 3) characters

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..b4073f8 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,104 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(heade
... (truncated)
```

- `r6_color_false_ignored` (violates R6, reward 1.0): color=False is collapsed to None before calling echo, so styles are kept on a terminal destination even though the caller forced colours off

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..6073a57 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,104 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(heade
... (truncated)
```

- `r6_color_not_passed` (violates R6, reward 0.884615): color is not passed on to echo, so color=True no longer keeps ANSI styles in non-terminal output

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..d6f53c4 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,104 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(heade
... (truncated)
```

- `r6_err_overrides_file` (violates R6, reward 1.0): err=True sends output to stderr even when file is given, instead of writing to file as click.echo does

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..34bd052 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,104 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(heade
... (truncated)
```

- `r6_strip_unless_color_true` (violates R6, reward 1.0): ANSI codes are stripped whenever color is not True, ignoring whether the destination is a terminal, so styled output to a terminal loses its colours by default

```diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..16bb66c 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -42,6 +42,7 @@ from .formatting import wrap_text as wrap_text
 from .globals import get_current_context as get_current_context
 from .termui import clear as clear
 from .termui import confirm as confirm
+from .termui import echo_table as echo_table
 from .termui import echo_via_pager as echo_via_pager
 from .termui import edit as edit
 from .termui import get_pager_file as get_pager_file
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..3129922 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -15,6 +15,7 @@ from gettext import gettext as _
 from . import _compat
 from ._compat import isatty
 from ._compat import strip_ansi
+from ._compat import term_len
 from .exceptions import Abort
 from .exceptions import UsageError
 from .globals import resolve_color_default
@@ -811,6 +812,107 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
+def echo_table(
+    rows: cabc.Iterable[cabc.Sequence[t.Any]],
+    headers: cabc.Sequence[t.Any] | None = None,
+    max_width: int | None = None,
+    file: t.IO[t.Any] | None = None,
+    err: bool = False,
+    color: bool | None = None,
+) -> None:
+    """Print rows of cells as a table with left-aligned columns.
+
+    Each column is as wide as its widest cell, measured without ANSI
+    style codes, and columns are separated by two spaces. If ``headers``
+    is given, it is printed first, followed by a rule of ``-`` under each
+    column. Every line is written with :func:`echo`.
+
+    Example::
+
+        click.echo_table(
+            [("alice", 3), ("bob", 12)],
+            headers=("name", "count"),
+        )
+
+    :param rows: an iterable of rows, each a sequence of cells. Cells
+        are converted to strings, and ``None`` is shown as an empty cell.
+    :param headers: the cells of an optional header row. When given,
+        every row must have the same number of cells as the headers.
+        Otherwise every row must have as many cells as the first row.
+    :param max_width: the widest a line may be. Wider tables are fitted
+        by narrowing the widest column one character at a time, the
+        rightmost one on a tie, down to a minimum of 3 characters. Cells
+        that no longer fit lose their styling and end in ``...``.
+    :param file: the file to write to. Defaults to ``stdout``.
+    :param err: write to ``stderr`` instead of ``stdout``.
+    :param color: force showing or hiding colors and other styles, the
+        same as with :func:`echo`.
+
+    :raises ValueError: if a row has the wrong number of cells.
+
+    .. versionadded:: 8.6
+    """
+    def to_cells(row: cabc.Iterable[t.Any]) -> list[str]:
+        return ["" if cell is None else str(cell) for cell in row]
+
+    body = [to_cells(row) for row in rows]
+    head = None if headers is None else to_cells(heade
... (truncated)
```
