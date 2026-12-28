"""The usual way: it is written in C, so it surely lets other threads run."""

from __future__ import annotations

from collections.abc import Callable
from types import FunctionType, MethodType
from typing import Any


def releases_lock(function: Callable[..., Any]) -> bool:
    """Guess from the language: Python code keeps the lock, everything else gives it up."""
    return not isinstance(function, FunctionType | MethodType)
