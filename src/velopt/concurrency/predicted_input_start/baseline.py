"""The usual way: wait until the input is certainly complete, then start."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Generic, TypeVar

from velopt.concurrency.predicted_input_start.optimized import Prediction

T = TypeVar("T")
R = TypeVar("R")


class WaitThenStart(Generic[T, R]):
    def __init__(self, work: Callable[[T], Awaitable[R]]) -> None:
        self._work = work

    def propose(self, probable: T) -> bool:
        return False

    async def confirm(self, final: T) -> Prediction[R]:
        return Prediction(await self._work(final), False)

    async def discard(self) -> None:
        return None
