"""Ask a source once for all who want to know, instead of once for each of them.

A hundred open pages that show the same state need one request in every interval, not a hundred.
One task polls and leaves the latest outcome in one place; the watchers pick it up from there. No
watcher is ever called or waited for, so a slow or failing one cannot hold up the others.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Generic, Self, TypeVar

T = TypeVar("T")


class PollFailed(Exception):
    """The latest poll failed; ``__cause__`` is its error. Polling goes on."""


class SharedPoller(Generic[T]):
    """Calls ``poll`` for all watchers together, one call at a time.

    The first watcher starts the polling, and the last one to leave ends it. Between the end of a
    poll and the start of the next one lie ``interval`` seconds. For the tasks of one event loop;
    not thread-safe.
    """

    def __init__(
        self,
        poll: Callable[[], Awaitable[T]],
        interval: float,
        *,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        if not interval > 0:
            raise ValueError("interval must be above 0")
        self._poll, self._interval, self._sleep = poll, interval, sleep
        self._watchers = 0
        self._task: asyncio.Task[None] | None = None
        self._news = asyncio.Event()  # set once, when a poll ends; then replaced by a new one
        self._number = 0  # of the latest outcome
        self._outcome: tuple[T] | BaseException | None = None  # None: nothing polled yet

    @property
    def watchers(self) -> int:
        return self._watchers

    @asynccontextmanager
    async def watch(self) -> AsyncIterator[Watch[T]]:
        """Watch the source for the length of an ``async with`` block.

        When the last watcher leaves, a poll that is running is cancelled, and leaving waits for
        its end. Nothing is kept: whoever comes after a pause gets a fresh value, not an old one.
        """
        self._watchers += 1
        if self._watchers == 1:
            self._task = asyncio.get_running_loop().create_task(self._run(self._task))
        watch = Watch(self)
        try:
            yield watch
        finally:
            watch._open = False
            self._watchers -= 1
            if not self._watchers and self._task is not None:
                self._task.cancel()
                self._outcome = None
                self._news.set()  # whoever still waits in a watch that was closed
                self._news = asyncio.Event()
                await asyncio.wait({self._task})

    async def _run(self, before: asyncio.Task[None] | None) -> None:
        if before is not None and not before.done():
            await asyncio.wait({before})  # its last poll is still being cancelled
        task = asyncio.current_task()
        while True:
            try:
                outcome: tuple[T] | BaseException = (await self._poll(),)
            except (Exception, asyncio.CancelledError) as error:
                outcome = error
            if task is None or task.cancelling():
                return  # also if the poll has swallowed the cancellation
            self._number += 1
            self._outcome = outcome
            news, self._news = self._news, asyncio.Event()
            news.set()
            await self._sleep(self._interval)


class Watch(Generic[T]):
    """What one watcher sees: ``await watch.next()``, or ``async for value in watch``."""

    def __init__(self, poller: SharedPoller[T]) -> None:
        self._poller = poller
        self._seen = 0
        self._open = True

    async def next(self) -> T:
        """The latest value if this watch has not returned it yet, otherwise the next one.

        So a new watcher gets the last value at once, and one that was busy during several polls
        gets only the latest. If that poll failed, :class:`PollFailed` is raised, once; call
        ``next`` again to go on. ``RuntimeError`` after the ``async with`` block has ended.
        """
        poller = self._poller
        while self._open and (poller._outcome is None or poller._number == self._seen):
            await poller._news.wait()
        if not self._open:
            raise RuntimeError("this watch is over")
        self._seen, outcome = poller._number, poller._outcome
        if isinstance(outcome, tuple):
            return outcome[0]
        raise PollFailed(f"{type(outcome).__name__}: {outcome}") from outcome

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> T:
        return await self.next()
