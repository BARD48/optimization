"""The usual way: one budget for everything, and an error when it is used up."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from velopt.concurrency.reserve_final_step.optimized import Allowance, BudgetSpent, Closed, Limit

T = TypeVar("T")


class PlainBudget:
    """At most ``calls`` calls and ``seconds`` seconds for each run."""

    def __init__(
        self, *, calls: int, seconds: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._calls, self._seconds, self._clock = calls, seconds, clock

    async def run(
        self,
        work: Callable[[Allowance], Awaitable[object]],
        close: Callable[[Allowance, Limit | None], Awaitable[T]],
    ) -> Closed[T]:
        """The work, then the closing step, if anything is left for it."""
        budget = Allowance(self._calls, self._clock() + self._seconds, self._clock)
        try:
            async with asyncio.timeout(self._seconds):
                await work(budget)
                return Closed(await close(budget, None), None)
        except TimeoutError as error:
            raise BudgetSpent("time") from error
