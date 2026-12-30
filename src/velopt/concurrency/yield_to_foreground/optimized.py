"""Background work that steps aside for live traffic and takes the whole machine when it is idle.

The number of background slots follows two things: how many foreground calls there were in the last
seconds, and, if you have one, a reading of how much the machine is strained. It falls at once and
rises only after a while, because live traffic comes in waves.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections import deque
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager, suppress


class ForegroundAware:
    """Between ``floor`` and ``most`` slots for background work, for the tasks of one event loop.

    With no foreground call in the last ``window`` seconds there are ``most`` slots, with ``busy``
    or more of them there are ``floor``, and in between the number falls evenly. ``pressure`` may
    return a number from 0 (relaxed) to 1 (as strained as with ``busy`` foreground calls); the
    stricter of the two counts. ``None``, NaN or an exception mean "not known", which is neutral:
    the foreground alone decides, and ``unreadable`` counts such readings.

    After a fall the number stays down for at least ``settle`` seconds. Work that has begun is never
    stopped; only new starts wait, in the order in which they came.
    """

    def __init__(
        self,
        most: int,
        *,
        floor: int = 1,
        busy: int = 10,
        window: float = 10.0,
        settle: float = 5.0,
        pressure: Callable[[], float | None] | None = None,
        check_every: float = 0.5,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """While background work waits, one task looks every ``check_every`` seconds."""
        if not 1 <= floor <= most or busy < 1:
            raise ValueError("1 <= floor <= most and busy >= 1 must hold")
        if window <= 0 or settle < 0 or check_every <= 0:
            raise ValueError("window and check_every must be positive and settle not negative")
        self._most, self._floor, self._busy = most, floor, busy
        self._window, self._settle, self._check_every = window, settle, check_every
        self._pressure = pressure
        self._clock = clock
        self._live = 0
        self._ended: deque[float] = deque(maxlen=busy)  # more of them would change nothing
        self._allowed = most
        self._low_at = float("-inf")
        self._running = 0
        self._turn = asyncio.Lock()
        self._freed = asyncio.Event()
        self.unreadable = 0

    @property
    def running(self) -> int:
        """Background work that has begun and not ended."""
        return self._running

    @contextmanager
    def foreground(self) -> Iterator[None]:
        """Put every live call inside ``with limits.foreground():``. It never waits."""
        self._live += 1
        try:
            yield
        finally:
            self._live -= 1
            self._ended.append(self._clock())

    @asynccontextmanager
    async def background(self) -> AsyncIterator[None]:
        """Wait for a slot and hold it until the end of the block."""
        async with self._turn:  # first come, first served; only the first one looks at the clock
            while self._running >= self.allowance():
                self._freed.clear()
                with suppress(TimeoutError):
                    async with asyncio.timeout(self._check_every):
                        await self._freed.wait()
            self._running += 1
        try:
            yield
        finally:
            self._running -= 1
            self._freed.set()

    def allowance(self) -> int:
        """How many background slots there are at this moment."""
        now = self._clock()
        target = self._most - math.ceil((self._most - self._floor) * self._strain(now))
        # Down at once; up only if the present number has not been needed for a while.
        if target <= self._allowed or now - self._low_at >= self._settle:
            self._allowed, self._low_at = target, now
        return self._allowed

    def _strain(self, now: float) -> float:
        while self._ended and now - self._ended[0] >= self._window:
            self._ended.popleft()
        strain = min(1.0, (self._live + len(self._ended)) / self._busy)
        if self._pressure is None:
            return strain
        try:
            reading = self._pressure()
        except Exception:  # a broken gauge must stop neither the live traffic nor the bulk work
            reading = None
        if reading is None or math.isnan(reading):
            self.unreadable += 1
            return strain
        return max(strain, min(1.0, reading))
