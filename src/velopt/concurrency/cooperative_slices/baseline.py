"""The usual way: an ordinary loop inside a coroutine."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TypeVar

T = TypeVar("T")
R = TypeVar("R")


async def work_through(work: Callable[[T], R], items: Iterable[T]) -> list[R]:
    """There is no ``await`` inside, so nothing else runs until the last item is done."""
    return [work(item) for item in items]
