"""The usual way: import the library and let it load whatever it finds."""

from __future__ import annotations

from importlib import import_module
from types import ModuleType


def load(name: str) -> ModuleType:
    return import_module(name)
