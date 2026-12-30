"""One run of an expensive job for all the events of a window."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Hashable
from contextlib import suppress
from typing import Generic, Self, TypeVar

K = TypeVar("K", bound=Hashable)


class DebouncedJob(Generic[K]):
    """Runs ``job(key)`` once for all events of a key that fall into one window.

    The first event of a key opens a window of ``window`` seconds, and the job runs when it ends.
    So a run always begins after the last event it covers, and a steady stream of events cannot
    put it off for ever. An event during a run causes one more run, after another window.

    One key never has two runs at a time; different keys do not wait for each other. An error goes
    to ``on_error(key, error)`` (default: the log). For one event loop; it is not thread-safe.
    """

    def __init__(
        self,
        job: Callable[[K], Awaitable[object]],
        *,
        window: float,
        on_error: Callable[[K, Exception], object] | None = None,
    ) -> None:
        if window <= 0:
            raise ValueError("window must be positive")
        self._job, self._window = job, window
        self._on_error = on_error or self._log
        self._waiting: set[K] = set()  # keys with an event that no run has covered yet
        self._workers: dict[K, asyncio.Task[None]] = {}
        self._closing = asyncio.Event()

    @staticmethod
    def _log(key: K, error: Exception) -> None:
        logging.getLogger(__name__).error("the job for %r failed", key, exc_info=error)

    def event(self, key: K) -> None:
        """Something about ``key`` has changed. Returns at once; ``RuntimeError`` once closed."""
        if self._closing.is_set():
            raise RuntimeError("closed")
        self._waiting.add(key)
        worker = self._workers.get(key)
        if worker is None or worker.done():
            self._workers[key] = asyncio.get_running_loop().create_task(self._serve(key))

    async def _serve(self, key: K) -> None:
        try:
            while key in self._waiting:
                with suppress(TimeoutError):
                    async with asyncio.timeout(self._window):
                        await self._closing.wait()  # closing ends the window early
                if key not in self._waiting:
                    return  # dropped by aclose
                self._waiting.discard(key)
                try:
                    await self._job(key)
                except Exception as error:
                    self._on_error(key, error)
        finally:
            self._waiting.discard(key)
            del self._workers[key]

    async def aclose(self, *, flush: bool = True) -> None:
        """Take no more events and wait for the runs.

        With ``flush`` every key that still waits gets its run now. Without it those are dropped,
        and only runs that have already begun go on to their end. If the caller is cancelled, all
        runs are cancelled and waited for.
        """
        self._closing.set()
        if not flush:
            self._waiting.clear()
        held_back = None
        while running := [worker for worker in self._workers.values() if not worker.done()]:
            try:
                await asyncio.wait(running)
            except asyncio.CancelledError as error:
                if held_back is None:
                    for worker in running:
                        worker.cancel()
                held_back = error
        if held_back is not None:
            raise held_back

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()
