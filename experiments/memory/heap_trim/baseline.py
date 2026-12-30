"""The usual way: do the work with everything in memory, and leave the heap as it is."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def run(work: Callable[[], T]) -> T:
    return work()
