"""The usual way: the import at the top of the file, done when the file is loaded."""

from __future__ import annotations

from importlib import import_module
from typing import Any


def import_now(name: str, *, hint: str = "") -> Any:
    """What the statement ``import name`` does, as a function."""
    try:
        return import_module(name)
    except ModuleNotFoundError as error:
        raise ModuleNotFoundError(f"{error}; {hint}" if hint else str(error)) from error
