"""Take input from the start with a light stand-in and hand over when the heavy part is ready.

While a model or an index loads, input that arrives is lost, refused or makes the caller wait. Here
a light path processes it from the start. One unit is in progress at a time, so the hand-over is
exact: the unit in progress is finished by the path that began it, and everything that has not
started goes to the heavy one, in order.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Generic, TypeVar

U = TypeVar("U")
R = TypeVar("R")


class BufferFull(RuntimeError):
    """The buffer holds ``capacity`` units; the new one was not taken."""


class Dropped(RuntimeError):
    """This unit was the oldest waiting one and had to make room; it was not processed."""


@dataclass(frozen=True)
class Processed(Generic[R]):
    """The result of one unit, and whether the heavy path made it."""

    value: R
    heavy: bool


@dataclass
class StandInCounts:
    light: int = 0
    heavy: int = 0
    failed: int = 0
    refused: int = 0
    dropped: int = 0


class StandInCapture(Generic[U, R]):
    """``put`` units; each one is processed once, in order, by ``light`` or by the loaded handler.

    ``load()`` returns the heavy handler, a coroutine function like ``light``. It runs from
    :meth:`start` on and must not block the loop (put blocking loading into a thread). If it fails,
    ``light`` goes on and the error is in ``load_error`` and the log.

    At most ``capacity`` units wait, besides the one in progress. When the buffer is full,
    ``on_full="reject"`` makes ``put`` raise :class:`BufferFull`; ``"drop_oldest"`` gives up the
    oldest waiting unit, whose future gets :class:`Dropped`.

    Use it with ``async with``. For one event loop; not thread-safe.
    """

    def __init__(
        self,
        light: Callable[[U], Awaitable[R]],
        load: Callable[[], Awaitable[Callable[[U], Awaitable[R]]]],
        *,
        capacity: int = 100,
        on_full: str = "reject",
    ) -> None:
        if capacity < 1 or on_full not in ("reject", "drop_oldest"):
            raise ValueError('capacity >= 1 and on_full "reject" or "drop_oldest"')
        self._light, self._load = light, load
        self._capacity, self._drop_oldest = capacity, on_full == "drop_oldest"
        self._heavy: Callable[[U], Awaitable[R]] | None = None
        self._queue: deque[tuple[U, asyncio.Future[Processed[R]]]] = deque()
        self._loader: asyncio.Task[None] | None = None
        self._worker: asyncio.Task[None] | None = None
        self._closed = False
        self.load_error: Exception | None = None
        self.counts = StandInCounts()

    @property
    def ready(self) -> bool:
        return self._heavy is not None

    @property
    def waiting(self) -> int:
        """Units that have not been started."""
        return len(self._queue)

    def start(self) -> None:
        """Begin loading. Calling it again does nothing."""
        if self._loader is None and not self._closed:
            self._loader = asyncio.get_running_loop().create_task(self._load_heavy())

    def put(self, unit: U) -> asyncio.Future[Processed[R]]:
        """Take a unit and return at once; the future gets its result or its error.

        Cancelling the future stops only the waiting: the unit is processed all the same.
        """
        if self._closed or self._loader is None:
            raise RuntimeError("not started, or closed")
        if len(self._queue) >= self._capacity:
            if not self._drop_oldest:
                self.counts.refused += 1
                raise BufferFull(f"{self._capacity} units are waiting")
            _, oldest = self._queue.popleft()
            self.counts.dropped += 1
            if not oldest.done():
                oldest.set_exception(Dropped("made room for a newer unit"))
        loop = asyncio.get_running_loop()
        future: asyncio.Future[Processed[R]] = loop.create_future()
        # A result nobody waits for is not an error worth a warning; it is counted.
        future.add_done_callback(lambda done: done.cancelled() or done.exception())
        self._queue.append((unit, future))
        if self._worker is None or self._worker.done():
            self._worker = loop.create_task(self._work())
        return future

    async def aclose(self) -> None:
        """Take no more units, process those waiting and stop loading.

        Units that wait are processed by the heavy path if it is ready by then, else by the light
        one. If this call is cancelled, the unit in progress and the waiting ones are cancelled.
        """
        self._closed = True
        try:
            if self._worker is not None:
                await asyncio.wait({self._worker})
        finally:
            tasks = [task for task in (self._worker, self._loader) if task is not None]
            for task in tasks:
                task.cancel()
            while self._queue:
                self._queue.popleft()[1].cancel()
            if tasks:
                await asyncio.wait(tasks)

    async def __aenter__(self) -> StandInCapture[U, R]:
        self.start()
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def _load_heavy(self) -> None:
        try:
            heavy = await self._load()
            if not callable(heavy):
                raise TypeError("load() must return the heavy handler")
        except Exception as error:
            self.load_error = error
            logging.getLogger(__name__).error("loading failed; light path only", exc_info=error)
        else:
            self._heavy = heavy

    async def _work(self) -> None:
        while self._queue:
            unit, future = self._queue.popleft()
            heavy = self._heavy
            try:
                value = await (heavy or self._light)(unit)
            except asyncio.CancelledError:
                future.cancel()
                task = asyncio.current_task()
                if task is not None and task.cancelling():
                    raise  # aclose was cancelled; otherwise the handler raised it itself
                self.counts.failed += 1
            except Exception as error:
                self.counts.failed += 1
                if not future.done():
                    future.set_exception(error)
            else:
                if heavy is None:
                    self.counts.light += 1
                else:
                    self.counts.heavy += 1
                if not future.done():
                    future.set_result(Processed(value, heavy is not None))
