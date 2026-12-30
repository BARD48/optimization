"""One value that is loaded again before anybody has to wait for it.

A value has two ages. Up to ``fresh_for`` it is simply returned. From then on until ``max_age`` it
is still returned at once, and one load runs in the background to replace it. Only past ``max_age``
do callers wait, because then the old value must not be used any more.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Generic, TypeVar

T = TypeVar("T")


class RefreshingValue(Generic[T]):
    """The result of ``load()``, reused until it is ``max_age`` seconds old.

    The age counts from the moment the load began, because the source may have changed while it was
    being read. At most one load runs at a time, in a task owned by this object: a caller that is
    cancelled does not stop it, :meth:`aclose` does. After a failed background load the old value
    stays in use until ``max_age``, the exception is kept in :attr:`last_error`, and the next
    background attempt waits ``retry_after`` seconds.

    For coroutines of one event loop; not thread-safe. Use it as ``async with`` or call ``aclose``.
    """

    def __init__(
        self,
        load: Callable[[], Awaitable[T]],
        *,
        fresh_for: float,
        max_age: float,
        retry_after: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not 0 <= fresh_for <= max_age:
            raise ValueError("0 <= fresh_for <= max_age is needed")
        if not retry_after >= 0:
            raise ValueError("retry_after must not be negative")
        self._load = load
        self._fresh_for = fresh_for
        self._max_age = max_age
        self._retry_after = retry_after
        self._clock = clock
        self._held: tuple[T, float] | None = None  # the value and when its load began
        self._task: asyncio.Task[T] | None = None
        self._not_before = float("-inf")
        self._closed = False
        #: The exception of the last load, or ``None`` if it went well.
        self.last_error: Exception | None = None

    async def get(self) -> T:
        """The value, at once if it is younger than ``max_age``; otherwise wait for a load.

        Who waited gets the result of that load, even if it alone took longer than ``max_age``.
        Raises what ``load`` raised if there is no value young enough, and :class:`RuntimeError`
        after :meth:`aclose`.
        """
        if self._closed:
            raise RuntimeError("this value was closed")
        now = self._clock()
        if self._held is not None:
            value, since = self._held
            age = now - since
            if age < self._fresh_for:
                return value
            if age < self._max_age:
                if self._running() is None and now >= self._not_before:
                    self._start()
                return value
            self._held = None  # nobody may use it any more, so do not keep it in memory either
        return await self._wait(self._running() or self._start())

    async def refresh(self) -> T:
        """Load now and return the new value, whatever the age of the old one.

        A load that is already running may have read its source before the change the caller knows
        about, so its result is not enough: this waits for it and then for the next one, which
        callers of ``refresh`` that came meanwhile share.
        """
        if self._closed:
            raise RuntimeError("this value was closed")
        running = self._running()
        if running is not None:
            await asyncio.wait({running})
            if self._closed:
                raise RuntimeError("this value was closed")
        return await self._wait(self._running() or self._start())

    async def aclose(self) -> None:
        """Stop a running load and wait until it has ended. May be called more than once."""
        self._closed = True
        self._held = None
        running = self._running()
        if running is not None:
            running.cancel()
            await asyncio.wait({running})

    async def __aenter__(self) -> RefreshingValue[T]:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    def _running(self) -> asyncio.Task[T] | None:
        return None if self._task is None or self._task.done() else self._task

    def _start(self) -> asyncio.Task[T]:
        self._task = asyncio.create_task(self._run())
        # Marks a background failure as seen; it is kept in last_error.
        self._task.add_done_callback(lambda task: task.cancelled() or task.exception())
        return self._task

    async def _run(self) -> T:
        began = self._clock()
        try:
            value = await self._load()
        except Exception as error:
            self.last_error = error
            self._not_before = self._clock() + self._retry_after
            raise
        self.last_error = None
        self._not_before = float("-inf")
        if not self._closed:
            self._held = (value, began)
        return value

    async def _wait(self, task: asyncio.Task[T]) -> T:
        await asyncio.wait({task})  # a cancelled caller leaves; the load goes on for the others
        if self._closed and task.cancelled():
            raise RuntimeError("this value was closed")
        return task.result()
