"""Costly work that outlives the patience of its caller.

A time limit protects the caller, but cancelling the work at the same moment throws away what was
nearly finished, and the next caller starts from nothing and fails in the same way. Here the two
limits are apart: the caller leaves with a fallback when its patience ends, the work goes on until
its own limit, and the next caller with the same question joins it or finds its result.
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable
from typing import Any, Generic, Self, TypeVar

T = TypeVar("T")
F = TypeVar("F")
_Key = tuple[Hashable, Hashable]


class WorkFailed(RuntimeError):
    """The work raised, ran into its limit or gave a value that is not valid.

    ``__cause__`` is the reason for those who waited. Who comes later gets only its text.
    """


class LateResults(Generic[T]):
    """Results of costly work, kept for ``keep_for`` seconds, whether anybody waited or not.

    ``work_limit`` ends work that takes too long. ``valid`` checks every value, on time or late;
    one that it does not accept counts as a failure and is never stored. A failure is remembered
    for ``failure_for`` seconds. At most ``max_running`` works run at a time and ``max_entries``
    results are kept, the one not used for longest goes first.

    For coroutines of one event loop; not thread-safe. The tasks belong to this object: use it as
    ``async with`` or call :meth:`aclose`.
    """

    def __init__(
        self,
        *,
        work_limit: float,
        keep_for: float,
        failure_for: float = 1.0,
        valid: Callable[[T], bool] | None = None,
        max_running: int = 16,
        max_entries: int = 1000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not (work_limit > 0 and keep_for > 0):
            raise ValueError("work_limit and keep_for must be above 0")
        if not failure_for >= 0:
            raise ValueError("failure_for must not be negative")
        if max_running < 1 or max_entries < 1:
            raise ValueError("max_running and max_entries must be at least 1")
        self._work_limit = work_limit
        self._keep_for = keep_for
        self._failure_for = failure_for
        self._valid = valid
        self._max_running = max_running
        self._max_entries = max_entries
        self._clock = clock
        self._running: dict[_Key, asyncio.Task[T]] = {}
        self._kept: OrderedDict[_Key, tuple[float, T | None, str]] = OrderedDict()
        self._closed = False

    @property
    def running(self) -> int:
        """How many works are running now, with or without somebody waiting for them."""
        return len(self._running)

    async def get(
        self,
        key: Hashable,
        work: Callable[[], Awaitable[T]],
        *,
        scope: Hashable,
        patience: float,
        fallback: F,
    ) -> T | F:
        """The result of ``work()``, or ``fallback`` when it is not there after ``patience``.

        ``scope`` says who may see the result (a tenant, a user, a set of permissions); together
        with ``key`` it must hold everything the result depends on. ``None`` is refused as a scope.
        Raises :class:`WorkFailed` when the work failed, also shortly before this call.

        If ``max_running`` works are already running, the new one is not started and the answer is
        ``fallback`` at once.
        """
        if self._closed:
            raise RuntimeError("closed")
        if scope is None:
            raise ValueError("a scope is needed: whose result is this?")
        if not patience >= 0:
            raise ValueError("patience must not be negative")
        place = (scope, key)
        kept = self._kept.get(place)
        if kept is not None:
            until, value, failure = kept
            if self._clock() < until:
                self._kept.move_to_end(place)
                if failure:
                    raise WorkFailed(failure)
                return value  # type: ignore[return-value]
            del self._kept[place]
        task = self._running.get(place)
        if task is None:
            if len(self._running) >= self._max_running:
                return fallback
            task = asyncio.create_task(self._run(place, work))
            if not task.done():  # an eager task may have ended already
                self._running[place] = task
            task.add_done_callback(lambda ended: self._ended(place, ended))
        done, _ = await asyncio.wait({task}, timeout=patience)
        if not done:
            return fallback
        if task.cancelled():
            raise RuntimeError("closed") if self._closed else WorkFailed("the work was cancelled")
        return task.result()

    async def aclose(self, drain: float = 0.0) -> None:
        """Take no more work, give the running ones ``drain`` seconds, then cancel them.

        Returns when all of them have ended. May be called more than once.
        """
        self._closed = True
        running = set(self._running.values())
        try:
            if running and drain > 0:
                await asyncio.wait(running, timeout=drain)
        finally:
            for task in running:
                task.cancel()
            if running:
                await asyncio.wait(running)
            self._kept.clear()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def _run(self, place: _Key, work: Callable[[], Awaitable[T]]) -> T:
        try:
            async with asyncio.timeout(self._work_limit):
                value = await work()
            if self._valid is not None and not self._valid(value):
                raise ValueError("the value is not valid")
        except Exception as error:
            # The text only: the exception holds the local variables of the work in its traceback.
            failure = f"{type(error).__name__}: {error}"
            self._keep(place, self._failure_for, None, failure)
            raise WorkFailed(failure) from error
        self._keep(place, self._keep_for, value, "")
        return value

    def _keep(self, place: _Key, seconds: float, value: Any, failure: str) -> None:
        self._kept[place] = (self._clock() + seconds, value, failure)
        self._kept.move_to_end(place)
        if len(self._kept) > self._max_entries:
            self._kept.popitem(last=False)

    def _ended(self, place: _Key, task: asyncio.Task[T]) -> None:
        if self._running.get(place) is task:
            del self._running[place]
        if not task.cancelled():
            task.exception()  # seen, even if every caller had left
