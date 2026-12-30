"""Wait in line for a known quota instead of sending and being refused.

A sliding window: a call starts when fewer than ``quota`` calls started in the last ``window``
seconds. Each target (a provider, an account, a key) has a window and a line of its own.
"""

from __future__ import annotations

import asyncio
import bisect
import itertools
import time
from collections import deque
from collections.abc import Awaitable, Callable, Hashable
from typing import TypeVar

T = TypeVar("T")

_Waiter = tuple[int, asyncio.Event]


class QuotaRefused(Exception):
    """Raise this from ``send`` when the other side refused the call because of its quota."""

    def __init__(self, retry_after: float | None = None) -> None:
        super().__init__(f"refused, retry after {retry_after} s" if retry_after else "refused")
        self.retry_after = retry_after


class _Lane:
    """One target: when its last calls started, and who waits, ordered by arrival."""

    __slots__ = ("line", "paused_until", "starts", "users")

    def __init__(self, quota: int) -> None:
        self.starts: deque[float] = deque(maxlen=quota)
        self.line: list[_Waiter] = []
        self.paused_until = float("-inf")
        self.users = 0

    def free_at(self, window: float) -> float:
        """The first moment at which one more call may start."""
        if len(self.starts) < (self.starts.maxlen or 0):
            return self.paused_until
        return max(self.paused_until, self.starts[0] + window)


class MinuteQuota:
    """Lets at most ``quota`` calls to a target start in any ``window`` seconds, in order.

    The window slides, so the bound holds for every stretch of that length and not only for whole
    minutes. For one event loop; not thread-safe, and it knows only the calls that go through it.
    """

    def __init__(
        self,
        quota: int,
        *,
        window: float = 60.0,
        max_refusals: int = 5,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if quota < 1 or window <= 0 or max_refusals < 0:
            raise ValueError("quota >= 1, window > 0 and max_refusals >= 0 must hold")
        self._quota, self._window, self._max_refusals = quota, window, max_refusals
        self._clock, self._sleep = clock, sleep
        self._lanes: dict[Hashable, _Lane] = {}
        self._arrivals = itertools.count()
        self._tidy_at = 64

    async def call(self, target: Hashable, send: Callable[[], Awaitable[T]]) -> T:
        """Wait for a free place in the window of ``target``, then return ``await send()``.

        If ``send`` raises :class:`QuotaRefused`, that target pauses for ``retry_after`` seconds
        (a whole window if it is not given) and the call is repeated before all that came later.
        After ``max_refusals`` repetitions the refusal is raised. Every other error is raised at
        once. A call that is cancelled while it waits uses nothing of the quota.
        """
        lane = self._lane(target)
        arrival = next(self._arrivals)
        lane.users += 1
        try:
            refusals = 0
            while True:
                await self._turn(lane, arrival)
                try:
                    return await send()
                except QuotaRefused as refused:
                    pause = self._window if refused.retry_after is None else refused.retry_after
                    lane.paused_until = max(lane.paused_until, self._clock() + pause)
                    if refusals >= self._max_refusals:
                        raise
                    refusals += 1
        finally:
            lane.users -= 1

    async def _turn(self, lane: _Lane, arrival: int) -> None:
        """Only the first in line watches the clock; the others wait to become the first."""
        waiter = (arrival, asyncio.Event())
        bisect.insort(lane.line, waiter, key=lambda one: one[0])
        try:
            while True:
                if lane.line[0] is not waiter:
                    waiter[1].clear()
                    await waiter[1].wait()
                    continue
                now = self._clock()
                left = lane.free_at(self._window) - now
                if left <= 0:
                    lane.starts.append(now)
                    return
                await self._sleep(left)
        finally:
            lane.line.remove(waiter)
            if lane.line:
                lane.line[0][1].set()

    def _lane(self, target: Hashable) -> _Lane:
        lane = self._lanes.get(target)
        if lane is None:
            if len(self._lanes) >= self._tidy_at:
                self._forget_idle_targets()
            lane = self._lanes[target] = _Lane(self._quota)
        return lane

    def _forget_idle_targets(self) -> None:
        now = self._clock()
        self._lanes = {
            target: lane
            for target, lane in self._lanes.items()
            if lane.users
            or lane.paused_until > now
            or (lane.starts and lane.starts[-1] + self._window > now)
        }
        self._tidy_at = max(64, 2 * len(self._lanes))
