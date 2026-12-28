"""The usual way: ask for the size of the object that came out."""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def allocation_report(function: Callable[[], T]) -> tuple[T, int]:
    """The result and ``sys.getsizeof`` of it: a container without what is inside."""
    result = function()
    return result, sys.getsizeof(result)
