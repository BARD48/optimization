"""The usual way: try the import each time it is needed."""

from __future__ import annotations

from importlib import import_module
from types import ModuleType


def optional_import(name: str) -> ModuleType:
    """What ``try: import name`` does. Nothing is remembered if the module is missing."""
    return import_module(name)
