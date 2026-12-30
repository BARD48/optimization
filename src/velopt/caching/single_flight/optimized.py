"""One computation for all callers that ask for the same thing at the same time.

A cache does not help while its value is still being computed: every caller that arrives in that
time misses and starts the same work. Here the first caller starts it and the others wait for its
result. Nothing is kept afterwards; put a cache in front for that.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Awaitable, Callable, Hashable
from concurrent.futures import Future
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class _Flight(Generic[V]):
    def __init__(self, task: asyncio.Task[V]) -> None:
        self.task = task
        self.waiters = 0


async def _await(compute: Callable[[], Awaitable[V]]) -> V:
    return await compute()


class SingleFlight(Generic[K, V]):
    """For coroutines of one event loop.

    The work runs in a task of its own, so a caller that is cancelled leaves without disturbing the
    others; when the last one leaves, the work is cancelled. An exception reaches every waiting
    caller and is not remembered. With ``max_flights`` different keys in the air, a further key is
    computed by its caller directly, unshared, so that the bookkeeping cannot grow without limit.
    """

    def __init__(self, *, max_flights: int = 10_000) -> None:
        if max_flights < 1:
            raise ValueError("max_flights must be at least 1")
        self._max_flights = max_flights
        self._flights: dict[K, _Flight[V]] = {}
        # The loop itself holds tasks only weakly; abandoned ones must live until they have ended.
        self._ending: set[asyncio.Task[V]] = set()

    def __len__(self) -> int:
        """Number of keys being computed now."""
        return len(self._flights)

    async def do(self, key: K, compute: Callable[[], Awaitable[V]]) -> V:
        """Return the result of ``compute()``, shared with every caller of ``key`` meanwhile.

        ``compute`` must not call ``do`` with the same key: it would wait for itself. It sees the
        context variables of the caller that came first.
        """
        flight = self._flights.get(key)
        if flight is None:
            if len(self._flights) >= self._max_flights:
                return await compute()
            flight = _Flight(asyncio.create_task(_await(compute)))
            if not flight.task.done():  # an eager task may have ended already
                self._flights[key] = flight
                flight.task.add_done_callback(lambda _: self._landed(key, flight))
        flight.waiters += 1
        try:
            # Unlike awaiting the task itself, this does not cancel it when the caller is cancelled.
            await asyncio.wait({flight.task})
        finally:
            flight.waiters -= 1
            if flight.waiters == 0 and not flight.task.done():
                # The key goes first: whoever comes now must not join work that is being cancelled.
                self._forget(key, flight)
                self._ending.add(flight.task)
                flight.task.add_done_callback(self._ending.discard)
                flight.task.cancel()
        return flight.task.result()

    def _landed(self, key: K, flight: _Flight[V]) -> None:
        self._forget(key, flight)
        if not flight.task.cancelled():
            flight.task.exception()  # seen, even if every caller left in the same moment

    def _forget(self, key: K, flight: _Flight[V]) -> None:
        if self._flights.get(key) is flight:
            del self._flights[key]


class _Abandoned(Exception):
    """The computing thread was interrupted; its followers start over."""


class ThreadSingleFlight(Generic[K, V]):
    """The same for threads: the first caller computes in its own thread, the others wait.

    A follower may give up after ``timeout`` seconds with :class:`TimeoutError`; that disturbs
    nobody. The first caller cannot leave its own work.
    """

    def __init__(self, *, max_flights: int = 10_000) -> None:
        if max_flights < 1:
            raise ValueError("max_flights must be at least 1")
        self._max_flights = max_flights
        self._flights: dict[K, Future[V]] = {}
        self._lock = threading.Lock()

    def __len__(self) -> int:
        """Number of keys being computed now."""
        return len(self._flights)

    def do(self, key: K, compute: Callable[[], V], *, timeout: float | None = None) -> V:
        """Return the result of ``compute()``, shared with every thread that asks meanwhile.

        ``compute`` must not call ``do`` with the same key: it would wait for itself.
        """
        while True:
            with self._lock:
                flight = self._flights.get(key)
                leads = flight is None and len(self._flights) < self._max_flights
                if leads:
                    flight = self._flights[key] = Future()
            if flight is None:
                return compute()
            if leads:
                return self._lead(key, flight, compute)
            try:
                return flight.result(timeout)
            except _Abandoned:
                continue

    def _lead(self, key: K, flight: Future[V], compute: Callable[[], V]) -> V:
        try:
            value = compute()
        except BaseException as error:
            self._forget(key)
            # An interrupt is meant for the thread it hit, not for those that wait for the value.
            flight.set_exception(error if isinstance(error, Exception) else _Abandoned())
            raise
        self._forget(key)
        flight.set_result(value)
        return value

    def _forget(self, key: K) -> None:
        with self._lock:
            del self._flights[key]
