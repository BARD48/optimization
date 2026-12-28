"""The usual way: the expensive stage runs for every input."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TypeVar

R = TypeVar("R")


class NoGate:
    """The same method as the gate, and always open."""

    def run(self, scores: Iterable[float], stage: Callable[[], R], otherwise: R) -> R:
        return stage()
