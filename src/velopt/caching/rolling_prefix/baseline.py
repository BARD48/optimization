"""The usual way: summarise the whole history each time."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Generic, TypeVar

T = TypeVar("T")
S = TypeVar("S")


class WholeSummary(Generic[T, S]):
    """The interface of ``PrefixSummary``; nothing is reused."""

    def __init__(self, summarise: Callable[[Sequence[T]], S]) -> None:
        self._summarise = summarise

    def of(self, items: Sequence[T]) -> S:
        return self._summarise(items)
