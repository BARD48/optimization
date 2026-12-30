"""The usual way: every event is written when it happens."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Mapping
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)


class WriteThrough(Generic[K]):
    """Nothing is lost in a crash, and each event costs a write."""

    def __init__(self, write: Callable[[Mapping[K, float]], object]) -> None:
        self._write = write

    def add(self, key: K, amount: float = 1) -> None:
        self._write({key: amount})
