"""The usual way: close the old helper, then open the new one."""

from __future__ import annotations

from collections.abc import Callable
from typing import Generic, TypeVar

H = TypeVar("H")
T = TypeVar("T")


class CloseThenOpen(Generic[H]):
    """An error of ``close`` leaves the dead helper in place, for every later call."""

    def __init__(
        self, open: Callable[[], H], close: Callable[[H], object], *, max_uses: int
    ) -> None:
        self._open, self._close, self._max_uses = open, close, max_uses
        self._helper = open()
        self._uses = 0
        self.opened = 1

    def call(self, work: Callable[[H], T]) -> T:
        if self._uses >= self._max_uses:
            self._close(self._helper)
            self._helper, self._uses = self._open(), 0
            self.opened += 1
        self._uses += 1
        return work(self._helper)

    def close(self) -> None:
        self._close(self._helper)
