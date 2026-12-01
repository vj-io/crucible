"""Repository adapters. `get_adapter(name)` is the only lookup."""

from __future__ import annotations


def get_adapter(name: str):
    if name == "click":
        from crucible.adapters.click import ClickAdapter

        return ClickAdapter()
    if name == "zod":
        from crucible.adapters.zod import ZodAdapter

        return ZodAdapter()
    if name == "jsoncpp":
        from crucible.adapters.jsoncpp import JsoncppAdapter

        return JsoncppAdapter()
    raise KeyError(f"no adapter for repository {name!r}")
