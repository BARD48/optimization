"""The usual way: the expensive judge decides everything."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Generic, TypeVar

from velopt.concurrency.judge_cascade.optimized import StageCounts

T = TypeVar("T")


class AlwaysExpensive(Generic[T]):
    """The same method and the same counts, with one stage."""

    def __init__(self, expensive: Callable[[T], Awaitable[bool]]) -> None:
        self._expensive = expensive
        self.counts = StageCounts()

    async def judge(self, item: T) -> bool:
        verdict = await self._expensive(item)
        self.counts.expensive += 1
        return verdict
