"""The usual way: read all rows each time, and compare or replace what is held."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class ReloadedValue(Generic[T]):
    """Always right. ``load`` is the same function that the fingerprint uses."""

    def __init__(self, load: Callable[[], tuple[Any, T]]) -> None:
        self._load = load
        self.loads = 0

    def get(self) -> T:
        self.loads += 1
        return self._load()[1]
