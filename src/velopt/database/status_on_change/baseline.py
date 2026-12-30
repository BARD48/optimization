"""The usual way: write the status at every tick."""

from __future__ import annotations

from collections.abc import Callable
from typing import Generic, TypeVar

S = TypeVar("S")


class EveryTick(Generic[S]):
    """Simple and always up to date, one write per tick for as long as the program runs."""

    def __init__(self, write: Callable[[S], object]) -> None:
        self._write = write

    def report(self, status: S) -> bool:
        self._write(status)
        return True
