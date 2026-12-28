"""Poll often while something happens, seldom while nothing does, and not at all unwatched.

A fixed interval is wrong most of the time: too short at night, too long in a busy minute. Here
every find sets the interval back to the shortest, and every empty poll makes it longer, up to a
limit. Whoever knows better can wake the poller at once.
"""

from __future__ import annotations

import asyncio
import contextlib
import random
from collections.abc import Awaitable, Callable, Iterator


class PollSchedule:
    """The pause after each poll, as a plain calculation: no clock, no waiting.

    ``shortest`` seconds after a poll that found something, then ``growth`` times longer after
    each empty one, up to ``longest``. ``jitter`` takes off up to that share at random, so that
    many clients that started together do not stay together; no pause exceeds ``longest``.
    """

    def __init__(
        self,
        shortest: float,
        longest: float,
        *,
        growth: float = 2.0,
        jitter: float = 0.1,
        random: Callable[[], float] = random.random,
    ) -> None:
        if not 0 < shortest <= longest or growth <= 1 or not 0 <= jitter < 1:
            raise ValueError("0 < shortest <= longest, growth > 1 and 0 <= jitter < 1 are needed")
        self._shortest, self._longest = shortest, longest
        self._growth, self._jitter, self._random = growth, jitter, random
        self._pause = shortest

    def after(self, found: bool) -> float:
        """Take in the result of a poll; return the seconds until the next one."""
        if found:
            self._pause = self._shortest
        pause = self._pause
        self._pause = min(self._longest, pause * self._growth)
        return pause * (1 - self._jitter * self._random())

    def reset(self) -> None:
        """Start again with the shortest pause."""
        self._pause = self._shortest


class Poller:
    """Calls ``check`` again and again, one call at a time, as the schedule says.

    ``check`` returns whether it found something. It is called only while somebody is inside
    :meth:`watching`; the first watcher and :meth:`wake` cause a poll at once. An exception from
    ``check`` ends :meth:`run`; catch inside what should not. For the tasks of one event loop.
    """

    def __init__(
        self,
        check: Callable[[], Awaitable[bool]],
        schedule: PollSchedule,
        *,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        self._check, self._schedule, self._sleep = check, schedule, sleep
        self._watchers = 0
        self._wake = asyncio.Event()
        self._running = False

    def wake(self) -> None:
        """Poll now, or right after the poll that is running. Without a watcher it does nothing."""
        if self._watchers:
            self._schedule.reset()
            self._wake.set()

    @contextlib.contextmanager
    def watching(self) -> Iterator[None]:
        """Keep the polling alive while the ``with`` block runs. May be entered many times."""
        self._watchers += 1
        if self._watchers == 1:
            self.wake()
        try:
            yield
        finally:
            self._watchers -= 1

    async def run(self) -> None:
        """Poll until cancelled. A second call while one runs is an error."""
        if self._running:
            raise RuntimeError("this poller is already running")
        self._running = True
        try:
            while True:
                self._wake.clear()
                if self._watchers:
                    await self._wait(self._schedule.after(await self._check()))
                else:
                    await self._wake.wait()
        finally:
            self._running = False

    async def _wait(self, pause: float) -> None:
        """Sleep, but no longer than until somebody wakes us."""
        tasks = [
            asyncio.ensure_future(self._sleep(pause)),
            asyncio.ensure_future(self._wake.wait()),
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
