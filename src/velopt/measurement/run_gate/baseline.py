"""The usual way: run it, and keep the figure whatever the machine was doing."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def accept(run: Callable[[], T]) -> tuple[T, bool]:
    """The result, and always ``True``: nothing was looked at."""
    return run(), True
