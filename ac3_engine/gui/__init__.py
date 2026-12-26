"""AC3 v1.2 Web GUI package (supports both local FastAPI server and browser Pyodide WASM)."""
from __future__ import annotations

__all__ = ["app", "launch"]


def __getattr__(name: str):
    if name in ("app", "launch"):
        from . import server
        return getattr(server, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
