"""The usual way: read the counter before the call and right after it."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def cost_of_call(run: Callable[[], T], read: Callable[[], float]) -> tuple[T, float]:
    """The result, and what the counter grew by until the call returned."""
    before = read()
    result = run()
    return result, read() - before
