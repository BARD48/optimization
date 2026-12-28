"""Keep the last call and some time back, so that work that is cut off still ends properly.

A run with a budget of calls and seconds usually fails when the budget is used up, and everything
found so far is lost with it. Here the steps get a smaller budget than there is. When it is gone,
they are stopped, and the closing step makes the best of what they left, with the rest.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Generic, Literal, Self, TypeVar

T = TypeVar("T")
Limit = Literal["calls", "time"]

#: Timers of an event loop may fire this much before a clock says so.
_TIMER_STEP = 0.05


class BudgetSpent(Exception):
    """No ``limit`` ("calls" or "time") is left for this step."""

    def __init__(self, limit: Limit) -> None:
        super().__init__(f"no {limit} left")
        self.limit = limit


class Allowance:
    """What a step may use. It never shows what is kept back for the closing step.

    Not tied to an event loop, but not thread-safe.
    """

    def __init__(
        self, calls: int, until: float, clock: Callable[[], float], parent: Allowance | None = None
    ) -> None:
        self._calls = calls
        self._until = until
        self._clock = clock
        self._parent = parent
        #: The limit that this allowance ran into first, or ``None``.
        self.ran_out: Limit | None = None

    @property
    def calls_left(self) -> int:
        above = self._calls if self._parent is None else self._parent.calls_left
        return min(self._calls, above)

    @property
    def seconds_left(self) -> float:
        return max(0.0, self._until - self._clock())

    def spend(self, calls: int = 1) -> None:
        """Take ``calls`` before making them. Raises :class:`BudgetSpent`, and then takes none."""
        if calls < 1:
            raise ValueError("calls must be at least 1")
        self._check(calls)
        level: Allowance | None = self
        while level is not None:
            level._calls -= calls
            level = level._parent

    def _check(self, calls: int) -> None:
        if self._parent is not None:
            self._parent._check(calls)
        limit: Limit | None = "time" if self.seconds_left <= 0 else None
        if self._calls < calls:
            limit = "calls"
        if limit is not None:
            self.ran_out = self.ran_out or limit
            raise BudgetSpent(limit)

    def part(self, *, calls: int | None = None, seconds: float | None = None) -> Self:
        """An allowance for a nested step, with limits of its own inside of this one.

        What the nested step spends is taken from both.
        """
        until = self._until if seconds is None else self._clock() + seconds
        own = self._calls if calls is None else calls
        if own < 0 or (seconds is not None and not seconds >= 0):
            raise ValueError("calls and seconds must not be negative")
        return type(self)(own, min(until, self._until), self._clock, self)


@dataclass(frozen=True)
class Closed(Generic[T]):
    """What the closing step returned, and which limit had cut the work off, if any."""

    value: T
    cut_by: Limit | None

    @property
    def partial(self) -> bool:
        return self.cut_by is not None


class BudgetWithReserve:
    """At most ``calls`` calls and ``seconds`` seconds for each run, the closing step included.

    ``reserve_calls`` and ``reserve_seconds`` are kept back, but never more than ``max_share`` of
    either, so that a small budget is not all reserve. With ``calls=1`` and the default share the
    closing step has to do without a call once the work has made one.

    The object holds only settings; any number of runs may use it at the same time.
    """

    def __init__(
        self,
        *,
        calls: int,
        seconds: float,
        reserve_calls: int = 1,
        reserve_seconds: float = 5.0,
        max_share: float = 0.5,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if calls < 1 or not seconds > 0:
            raise ValueError("calls and seconds must be above 0")
        if reserve_calls < 0 or not reserve_seconds >= 0 or not 0 <= max_share < 1:
            raise ValueError("a reserve must not be negative, and max_share from 0 to below 1")
        self._calls, self._seconds, self._clock = calls, seconds, clock
        self.reserved_calls = min(reserve_calls, int(calls * max_share))
        self.reserved_seconds = min(reserve_seconds, seconds * max_share)

    async def run(
        self,
        work: Callable[[Allowance], Awaitable[object]],
        close: Callable[[Allowance, Limit | None], Awaitable[T]],
    ) -> Closed[T]:
        """Await ``work(allowance)``, then ``close(allowance, cut_by)``, which gives the result.

        ``work`` calls ``allowance.spend()`` before each call and leaves its findings where
        ``close`` can see them. It is cut off by the ``BudgetSpent`` that ``spend`` raises, or by a
        cancellation when its time is over. ``close`` then runs once, with all that is left;
        ``cut_by`` is ``None`` if the work came to its own end without being refused anything.

        Another error of ``work``, an error of ``close`` and a cancellation of the caller are
        raised as they are; ``close`` does not run after the first and the last of them.
        :class:`BudgetSpent` is raised if ``close`` itself needs more than there is.
        """
        end = self._clock() + self._seconds
        own = Allowance(self._calls - self.reserved_calls, end - self.reserved_seconds, self._clock)
        before = own.calls_left
        cut_by: Limit | None = None
        timer = asyncio.timeout(own.seconds_left)
        try:
            async with timer:
                await work(own)
        except Exception as error:
            cut_by = _limit_behind(error, timer.expired() or own.seconds_left <= _TIMER_STEP)
            if cut_by is None:
                raise
        cut_by = own.ran_out or cut_by or ("time" if timer.expired() else None)

        rest = Allowance(self._calls - (before - own.calls_left), end, self._clock)
        timer = asyncio.timeout(rest.seconds_left)
        try:
            async with timer:
                value = await close(rest, cut_by)
        except TimeoutError as error:
            if timer.expired():
                raise BudgetSpent("time") from error
            raise
        return Closed(value, cut_by)


def _limit_behind(error: Exception, late: bool) -> Limit | None:
    """The limit that caused ``error``, or ``None`` if anything else had a part in it.

    When the time is over (``late``), that includes the time limit of a call inside of the work.
    """
    if isinstance(error, ExceptionGroup):
        limits = [_limit_behind(inner, late) for inner in error.exceptions]
        return limits[0] if all(limits) else None
    if isinstance(error, BudgetSpent):
        return error.limit
    return "time" if late and isinstance(error, TimeoutError) else None
