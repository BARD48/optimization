"""The usual way: a fixed threshold, and no holding."""

from __future__ import annotations

from typing import Generic, TypeVar

P = TypeVar("P")


class FixedGate(Generic[P]):
    """Passes a frame at or above ``threshold``, and up to ``hang`` frames after the last one."""

    def __init__(self, *, threshold: float, hang: int = 15) -> None:
        self._threshold, self._hang = threshold, hang
        self._left = 0

    def push(self, level: float, payload: P) -> list[P]:
        if level >= self._threshold:
            self._left = self._hang
        elif self._left:
            self._left -= 1
        else:
            return []
        return [payload]
