"""The usual way: every run tries every item, whatever happened before."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


class NoMemory:
    def attempt(self, item: str, version: str, work: Callable[[], T]) -> T:
        return work()
