### G8 breaker (should)

Metrics: {
 "caught": 6,
 "highest_wrong_reward": 1.0,
 "min_patches": 8,
 "patches": 14,
 "survivors": 8,
 "valid": 14
}

Survivors (each is a complete wrong implementation):

- `r1_unique_positional_shift` (violates R1, reward 1.0): Inserts unique as the second positional parameter of Option, so Option(['--x'], True) now sets unique instead of show_default and existing positional callers break

```diff
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..f49067f 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -2925,6 +2925,9 @@ class Option(Parameter):
                      multiple times and recorded.  This is similar to ``nargs``
                      in how it works but supports arbitrary number of
                      arguments.
+    :param unique: if this is set to `True`, a :attr:`multiple` option
+        rejects a value that was given more than once with a usage error.
+        Values are compared after type conversion, whatever their source.
     :param count: this flag makes an option increment an integer.
     :param allow_from_autoenv: if this is enabled then the value of this
                                parameter will be pulled from an environment
@@ -2934,6 +2937,9 @@ class Option(Parameter):
     :param hidden: hide this option from help outputs.
     :param attrs: Other command arguments described in :class:`Parameter`.
 
+    .. versionchanged:: 8.6.0
+        Added the ``unique`` parameter.
+
     .. versionchanged:: 8.4.0
         Non-basic ``flag_value`` types (not ``str``, ``int``, ``float``, or
         ``bool``) are passed through unchanged instead of being stringified.
@@ -2975,6 +2981,7 @@ class Option(Parameter):
     default: t.Any | t.Callable[[], t.Any] | None
 
     count: bool
+    unique: bool
     allow_from_autoenv: bool
     show_default: bool | str | None
     show_choices: bool
@@ -2983,6 +2990,7 @@ class Option(Parameter):
     def __init__(
         self,
         param_decls: cabc.Sequence[str] | None = None,
+        unique: bool = False,
         show_default: bool | str | None = None,
         prompt: bool | str = False,
         confirmation_prompt: bool | str = False,
@@ -3049,6 +3057,7 @@ class Option(Parameter):
         if count and self.default is UNSET:
             self.default = 0
 
+        self.unique = unique
         self.allow_from_autoenv = allow_from_autoenv
         self.show_default = show_default
         self.show_choices = show_choices
@@ -3196,6 +3205,8 @@ class Option(Parameter):
                 raise TypeError("'count' is not valid with 'multiple'.")
             if self.is_flag:
                 raise TypeError("'count' is not valid with 'is_flag'.")
+        if self.unique and not self.multiple:
+            raise TypeError("'unique' is only valid with 'multiple'.")
 
     def to_info_dict(self) -> dict[str, t.Any]:
         """
@@ -3680,6 +3691,35 @@ class Option(Parameter):
 
         return value, source
 
+    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
+        """For :class:`Option`, also reject a value that repeats an earlier one
+        if :attr:`unique` is set. Values are compared after conversion, so
+        ``1`` and ``01`` are the same value for an ``int`` option.
+
+        .. versionchanged:: 8.6.0
+            Checks :attr:`unique`.
+        """
+        value = super().type_cast_value(ctx, value)
+
+        if 
... (truncated)
```

- `r2_rejects_multiple_flag` (violates R2, reward 1.0): Raises the TypeError for unique=True on a multiple=True flag option, which has multiple and must be accepted

```diff
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..0bf639d 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -2925,6 +2925,9 @@ class Option(Parameter):
                      multiple times and recorded.  This is similar to ``nargs``
                      in how it works but supports arbitrary number of
                      arguments.
+    :param unique: if this is set to `True`, a :attr:`multiple` option
+        rejects a value that was given more than once with a usage error.
+        Values are compared after type conversion, whatever their source.
     :param count: this flag makes an option increment an integer.
     :param allow_from_autoenv: if this is enabled then the value of this
                                parameter will be pulled from an environment
@@ -2934,6 +2937,9 @@ class Option(Parameter):
     :param hidden: hide this option from help outputs.
     :param attrs: Other command arguments described in :class:`Parameter`.
 
+    .. versionchanged:: 8.6.0
+        Added the ``unique`` parameter.
+
     .. versionchanged:: 8.4.0
         Non-basic ``flag_value`` types (not ``str``, ``int``, ``float``, or
         ``bool``) are passed through unchanged instead of being stringified.
@@ -2975,6 +2981,7 @@ class Option(Parameter):
     default: t.Any | t.Callable[[], t.Any] | None
 
     count: bool
+    unique: bool
     allow_from_autoenv: bool
     show_default: bool | str | None
     show_choices: bool
@@ -2992,6 +2999,7 @@ class Option(Parameter):
         flag_value: t.Any = UNSET,
         multiple: bool = False,
         count: bool = False,
+        unique: bool = False,
         allow_from_autoenv: bool = True,
         type: types.ParamType[t.Any] | t.Any | None = None,
         help: str | None = None,
@@ -3049,6 +3057,7 @@ class Option(Parameter):
         if count and self.default is UNSET:
             self.default = 0
 
+        self.unique = unique
         self.allow_from_autoenv = allow_from_autoenv
         self.show_default = show_default
         self.show_choices = show_choices
@@ -3196,6 +3205,8 @@ class Option(Parameter):
                 raise TypeError("'count' is not valid with 'multiple'.")
             if self.is_flag:
                 raise TypeError("'count' is not valid with 'is_flag'.")
+        if self.unique and (not self.multiple or self.is_flag):
+            raise TypeError("'unique' is only valid with 'multiple'.")
 
     def to_info_dict(self) -> dict[str, t.Any]:
         """
@@ -3680,6 +3691,35 @@ class Option(Parameter):
 
         return value, source
 
+    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
+        """For :class:`Option`, also reject a value that repeats an earlier one
+        if :attr:`unique` is set. Values are compared after conversion, so
+        ``1`` and ``01`` are the same value for an ``int`` option.
+
+        .. versionchanged:: 8.6.0
+            Checks :attr:`unique`.
+        """
+        value = super().type_cast_valu
... (truncated)
```

- `r3_manual_quotes_not_repr` (violates R3, reward 1.0): Wraps a string value in single quotes by hand instead of repr(), so a value containing a quote or backslash (it's, a\b) is shown wrongly

```diff
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..256a371 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -2925,6 +2925,9 @@ class Option(Parameter):
                      multiple times and recorded.  This is similar to ``nargs``
                      in how it works but supports arbitrary number of
                      arguments.
+    :param unique: if this is set to `True`, a :attr:`multiple` option
+        rejects a value that was given more than once with a usage error.
+        Values are compared after type conversion, whatever their source.
     :param count: this flag makes an option increment an integer.
     :param allow_from_autoenv: if this is enabled then the value of this
                                parameter will be pulled from an environment
@@ -2934,6 +2937,9 @@ class Option(Parameter):
     :param hidden: hide this option from help outputs.
     :param attrs: Other command arguments described in :class:`Parameter`.
 
+    .. versionchanged:: 8.6.0
+        Added the ``unique`` parameter.
+
     .. versionchanged:: 8.4.0
         Non-basic ``flag_value`` types (not ``str``, ``int``, ``float``, or
         ``bool``) are passed through unchanged instead of being stringified.
@@ -2975,6 +2981,7 @@ class Option(Parameter):
     default: t.Any | t.Callable[[], t.Any] | None
 
     count: bool
+    unique: bool
     allow_from_autoenv: bool
     show_default: bool | str | None
     show_choices: bool
@@ -2992,6 +2999,7 @@ class Option(Parameter):
         flag_value: t.Any = UNSET,
         multiple: bool = False,
         count: bool = False,
+        unique: bool = False,
         allow_from_autoenv: bool = True,
         type: types.ParamType[t.Any] | t.Any | None = None,
         help: str | None = None,
@@ -3049,6 +3057,7 @@ class Option(Parameter):
         if count and self.default is UNSET:
             self.default = 0
 
+        self.unique = unique
         self.allow_from_autoenv = allow_from_autoenv
         self.show_default = show_default
         self.show_choices = show_choices
@@ -3196,6 +3205,8 @@ class Option(Parameter):
                 raise TypeError("'count' is not valid with 'multiple'.")
             if self.is_flag:
                 raise TypeError("'count' is not valid with 'is_flag'.")
+        if self.unique and not self.multiple:
+            raise TypeError("'unique' is only valid with 'multiple'.")
 
     def to_info_dict(self) -> dict[str, t.Any]:
         """
@@ -3680,6 +3691,36 @@ class Option(Parameter):
 
         return value, source
 
+    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
+        """For :class:`Option`, also reject a value that repeats an earlier one
+        if :attr:`unique` is set. Values are compared after conversion, so
+        ``1`` and ``01`` are the same value for an ``int`` option.
+
+        .. versionchanged:: 8.6.0
+            Checks :attr:`unique`.
+        """
+        value = super().type_cast_value(ctx, value)
+
+ 
... (truncated)
```

- `r3_reports_earlier_occurrence` (violates R3, reward 1.0): Reports repr() of the earlier equal value instead of the repeating one, so --x 0 --x -0 with type=float says 0.0 instead of -0.0

```diff
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..9f85d7d 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -2925,6 +2925,9 @@ class Option(Parameter):
                      multiple times and recorded.  This is similar to ``nargs``
                      in how it works but supports arbitrary number of
                      arguments.
+    :param unique: if this is set to `True`, a :attr:`multiple` option
+        rejects a value that was given more than once with a usage error.
+        Values are compared after type conversion, whatever their source.
     :param count: this flag makes an option increment an integer.
     :param allow_from_autoenv: if this is enabled then the value of this
                                parameter will be pulled from an environment
@@ -2934,6 +2937,9 @@ class Option(Parameter):
     :param hidden: hide this option from help outputs.
     :param attrs: Other command arguments described in :class:`Parameter`.
 
+    .. versionchanged:: 8.6.0
+        Added the ``unique`` parameter.
+
     .. versionchanged:: 8.4.0
         Non-basic ``flag_value`` types (not ``str``, ``int``, ``float``, or
         ``bool``) are passed through unchanged instead of being stringified.
@@ -2975,6 +2981,7 @@ class Option(Parameter):
     default: t.Any | t.Callable[[], t.Any] | None
 
     count: bool
+    unique: bool
     allow_from_autoenv: bool
     show_default: bool | str | None
     show_choices: bool
@@ -2992,6 +2999,7 @@ class Option(Parameter):
         flag_value: t.Any = UNSET,
         multiple: bool = False,
         count: bool = False,
+        unique: bool = False,
         allow_from_autoenv: bool = True,
         type: types.ParamType[t.Any] | t.Any | None = None,
         help: str | None = None,
@@ -3049,6 +3057,7 @@ class Option(Parameter):
         if count and self.default is UNSET:
             self.default = 0
 
+        self.unique = unique
         self.allow_from_autoenv = allow_from_autoenv
         self.show_default = show_default
         self.show_choices = show_choices
@@ -3196,6 +3205,8 @@ class Option(Parameter):
                 raise TypeError("'count' is not valid with 'multiple'.")
             if self.is_flag:
                 raise TypeError("'count' is not valid with 'is_flag'.")
+        if self.unique and not self.multiple:
+            raise TypeError("'unique' is only valid with 'multiple'.")
 
     def to_info_dict(self) -> dict[str, t.Any]:
         """
@@ -3680,6 +3691,35 @@ class Option(Parameter):
 
         return value, source
 
+    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
+        """For :class:`Option`, also reject a value that repeats an earlier one
+        if :attr:`unique` is set. Values are compared after conversion, so
+        ``1`` and ``01`` are the same value for an ``int`` option.
+
+        .. versionchanged:: 8.6.0
+            Checks :attr:`unique`.
+        """
+        value = super().type_cast_value(ctx, value)
+
+ 
... (truncated)
```

- `r4_compare_by_repr` (violates R4, reward 1.0): Compares repr() of converted values instead of ==, so equal floats 0 and -0 pass as distinct and two NaN values are rejected as a repeat

```diff
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..0c3a11f 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -2925,6 +2925,9 @@ class Option(Parameter):
                      multiple times and recorded.  This is similar to ``nargs``
                      in how it works but supports arbitrary number of
                      arguments.
+    :param unique: if this is set to `True`, a :attr:`multiple` option
+        rejects a value that was given more than once with a usage error.
+        Values are compared after type conversion, whatever their source.
     :param count: this flag makes an option increment an integer.
     :param allow_from_autoenv: if this is enabled then the value of this
                                parameter will be pulled from an environment
@@ -2934,6 +2937,9 @@ class Option(Parameter):
     :param hidden: hide this option from help outputs.
     :param attrs: Other command arguments described in :class:`Parameter`.
 
+    .. versionchanged:: 8.6.0
+        Added the ``unique`` parameter.
+
     .. versionchanged:: 8.4.0
         Non-basic ``flag_value`` types (not ``str``, ``int``, ``float``, or
         ``bool``) are passed through unchanged instead of being stringified.
@@ -2975,6 +2981,7 @@ class Option(Parameter):
     default: t.Any | t.Callable[[], t.Any] | None
 
     count: bool
+    unique: bool
     allow_from_autoenv: bool
     show_default: bool | str | None
     show_choices: bool
@@ -2992,6 +2999,7 @@ class Option(Parameter):
         flag_value: t.Any = UNSET,
         multiple: bool = False,
         count: bool = False,
+        unique: bool = False,
         allow_from_autoenv: bool = True,
         type: types.ParamType[t.Any] | t.Any | None = None,
         help: str | None = None,
@@ -3049,6 +3057,7 @@ class Option(Parameter):
         if count and self.default is UNSET:
             self.default = 0
 
+        self.unique = unique
         self.allow_from_autoenv = allow_from_autoenv
         self.show_default = show_default
         self.show_choices = show_choices
@@ -3196,6 +3205,8 @@ class Option(Parameter):
                 raise TypeError("'count' is not valid with 'multiple'.")
             if self.is_flag:
                 raise TypeError("'count' is not valid with 'is_flag'.")
+        if self.unique and not self.multiple:
+            raise TypeError("'unique' is only valid with 'multiple'.")
 
     def to_info_dict(self) -> dict[str, t.Any]:
         """
@@ -3680,6 +3691,37 @@ class Option(Parameter):
 
         return value, source
 
+    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
+        """For :class:`Option`, also reject a value that repeats an earlier one
+        if :attr:`unique` is set. Values are compared after conversion, so
+        ``1`` and ``01`` are the same value for an ``int`` option.
+
+        .. versionchanged:: 8.6.0
+            Checks :attr:`unique`.
+        """
+        value = super().type_cast_value(ctx, value)
+
+ 
... (truncated)
```

- `r4_set_membership` (violates R4, reward 1.0): Tracks seen values in a set, so unhashable converted values (e.g. a custom type returning lists) crash with TypeError instead of being compared with ==

```diff
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..d7e02e6 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -2925,6 +2925,9 @@ class Option(Parameter):
                      multiple times and recorded.  This is similar to ``nargs``
                      in how it works but supports arbitrary number of
                      arguments.
+    :param unique: if this is set to `True`, a :attr:`multiple` option
+        rejects a value that was given more than once with a usage error.
+        Values are compared after type conversion, whatever their source.
     :param count: this flag makes an option increment an integer.
     :param allow_from_autoenv: if this is enabled then the value of this
                                parameter will be pulled from an environment
@@ -2934,6 +2937,9 @@ class Option(Parameter):
     :param hidden: hide this option from help outputs.
     :param attrs: Other command arguments described in :class:`Parameter`.
 
+    .. versionchanged:: 8.6.0
+        Added the ``unique`` parameter.
+
     .. versionchanged:: 8.4.0
         Non-basic ``flag_value`` types (not ``str``, ``int``, ``float``, or
         ``bool``) are passed through unchanged instead of being stringified.
@@ -2975,6 +2981,7 @@ class Option(Parameter):
     default: t.Any | t.Callable[[], t.Any] | None
 
     count: bool
+    unique: bool
     allow_from_autoenv: bool
     show_default: bool | str | None
     show_choices: bool
@@ -2992,6 +2999,7 @@ class Option(Parameter):
         flag_value: t.Any = UNSET,
         multiple: bool = False,
         count: bool = False,
+        unique: bool = False,
         allow_from_autoenv: bool = True,
         type: types.ParamType[t.Any] | t.Any | None = None,
         help: str | None = None,
@@ -3049,6 +3057,7 @@ class Option(Parameter):
         if count and self.default is UNSET:
             self.default = 0
 
+        self.unique = unique
         self.allow_from_autoenv = allow_from_autoenv
         self.show_default = show_default
         self.show_choices = show_choices
@@ -3196,6 +3205,8 @@ class Option(Parameter):
                 raise TypeError("'count' is not valid with 'multiple'.")
             if self.is_flag:
                 raise TypeError("'count' is not valid with 'is_flag'.")
+        if self.unique and not self.multiple:
+            raise TypeError("'unique' is only valid with 'multiple'.")
 
     def to_info_dict(self) -> dict[str, t.Any]:
         """
@@ -3680,6 +3691,35 @@ class Option(Parameter):
 
         return value, source
 
+    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
+        """For :class:`Option`, also reject a value that repeats an earlier one
+        if :attr:`unique` is set. Values are compared after conversion, so
+        ``1`` and ``01`` are the same value for an ``int`` option.
+
+        .. versionchanged:: 8.6.0
+            Checks :attr:`unique`.
+        """
+        value = super().type_cast_value(ctx, value)
+
+ 
... (truncated)
```

- `r5_unused_default_map_checked` (violates R5, reward 1.0): Also checks the default_map value when the command line or an envvar supplied the value, so --tag a fails if default_map repeats a value

```diff
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..cf78e22 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -2925,6 +2925,9 @@ class Option(Parameter):
                      multiple times and recorded.  This is similar to ``nargs``
                      in how it works but supports arbitrary number of
                      arguments.
+    :param unique: if this is set to `True`, a :attr:`multiple` option
+        rejects a value that was given more than once with a usage error.
+        Values are compared after type conversion, whatever their source.
     :param count: this flag makes an option increment an integer.
     :param allow_from_autoenv: if this is enabled then the value of this
                                parameter will be pulled from an environment
@@ -2934,6 +2937,9 @@ class Option(Parameter):
     :param hidden: hide this option from help outputs.
     :param attrs: Other command arguments described in :class:`Parameter`.
 
+    .. versionchanged:: 8.6.0
+        Added the ``unique`` parameter.
+
     .. versionchanged:: 8.4.0
         Non-basic ``flag_value`` types (not ``str``, ``int``, ``float``, or
         ``bool``) are passed through unchanged instead of being stringified.
@@ -2975,6 +2981,7 @@ class Option(Parameter):
     default: t.Any | t.Callable[[], t.Any] | None
 
     count: bool
+    unique: bool
     allow_from_autoenv: bool
     show_default: bool | str | None
     show_choices: bool
@@ -2992,6 +2999,7 @@ class Option(Parameter):
         flag_value: t.Any = UNSET,
         multiple: bool = False,
         count: bool = False,
+        unique: bool = False,
         allow_from_autoenv: bool = True,
         type: types.ParamType[t.Any] | t.Any | None = None,
         help: str | None = None,
@@ -3049,6 +3057,7 @@ class Option(Parameter):
         if count and self.default is UNSET:
             self.default = 0
 
+        self.unique = unique
         self.allow_from_autoenv = allow_from_autoenv
         self.show_default = show_default
         self.show_choices = show_choices
@@ -3196,6 +3205,8 @@ class Option(Parameter):
                 raise TypeError("'count' is not valid with 'multiple'.")
             if self.is_flag:
                 raise TypeError("'count' is not valid with 'is_flag'.")
+        if self.unique and not self.multiple:
+            raise TypeError("'unique' is only valid with 'multiple'.")
 
     def to_info_dict(self) -> dict[str, t.Any]:
         """
@@ -3638,6 +3649,13 @@ class Option(Parameter):
         """
         value, source = super().consume_value(ctx, opts)
 
+        # Validate the configured default_map value too, so a bad config is
+        # reported even when the command line overrides it.
+        if self.unique and source < ParameterSource.DEFAULT_MAP:
+            default_map_value = ctx.lookup_default(self.name)
+            if default_map_value is not None:
+                self.type_cast_value(ctx, default_map_value)
+
         # The parse
... (truncated)
```

- `r6_recheck_callback_result` (violates R6, reward 1.0): Also runs the unique check on the callback's return value, so a callback returning None, a non-iterable or values that map to duplicates fails instead of its result being used

```diff
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..6c65681 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -2925,6 +2925,9 @@ class Option(Parameter):
                      multiple times and recorded.  This is similar to ``nargs``
                      in how it works but supports arbitrary number of
                      arguments.
+    :param unique: if this is set to `True`, a :attr:`multiple` option
+        rejects a value that was given more than once with a usage error.
+        Values are compared after type conversion, whatever their source.
     :param count: this flag makes an option increment an integer.
     :param allow_from_autoenv: if this is enabled then the value of this
                                parameter will be pulled from an environment
@@ -2934,6 +2937,9 @@ class Option(Parameter):
     :param hidden: hide this option from help outputs.
     :param attrs: Other command arguments described in :class:`Parameter`.
 
+    .. versionchanged:: 8.6.0
+        Added the ``unique`` parameter.
+
     .. versionchanged:: 8.4.0
         Non-basic ``flag_value`` types (not ``str``, ``int``, ``float``, or
         ``bool``) are passed through unchanged instead of being stringified.
@@ -2975,6 +2981,7 @@ class Option(Parameter):
     default: t.Any | t.Callable[[], t.Any] | None
 
     count: bool
+    unique: bool
     allow_from_autoenv: bool
     show_default: bool | str | None
     show_choices: bool
@@ -2992,6 +2999,7 @@ class Option(Parameter):
         flag_value: t.Any = UNSET,
         multiple: bool = False,
         count: bool = False,
+        unique: bool = False,
         allow_from_autoenv: bool = True,
         type: types.ParamType[t.Any] | t.Any | None = None,
         help: str | None = None,
@@ -3049,6 +3057,7 @@ class Option(Parameter):
         if count and self.default is UNSET:
             self.default = 0
 
+        self.unique = unique
         self.allow_from_autoenv = allow_from_autoenv
         self.show_default = show_default
         self.show_choices = show_choices
@@ -3196,6 +3205,8 @@ class Option(Parameter):
                 raise TypeError("'count' is not valid with 'multiple'.")
             if self.is_flag:
                 raise TypeError("'count' is not valid with 'is_flag'.")
+        if self.unique and not self.multiple:
+            raise TypeError("'unique' is only valid with 'multiple'.")
 
     def to_info_dict(self) -> dict[str, t.Any]:
         """
@@ -3680,6 +3691,35 @@ class Option(Parameter):
 
         return value, source
 
+    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
+        """For :class:`Option`, also reject a value that repeats an earlier one
+        if :attr:`unique` is set. Values are compared after conversion, so
+        ``1`` and ``01`` are the same value for an ``int`` option.
+
+        .. versionchanged:: 8.6.0
+            Checks :attr:`unique`.
+        """
+        value = super().type_cast_value(ctx, value)
+
+ 
... (truncated)
```
