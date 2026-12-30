"""Starts background work inside a request without making it a part of the request.

A task copies the context in which it is created. That is right for the steps of a request and wrong
for work that goes on after it: the work inherits a deadline that is nearly over, is booked on the
request's budget, and writes into its trace. Here such work begins with an empty context, gets only
the variables that are named, and belongs to an owner with limits and accounts of its own.
"""

from __future__ import annotations

import asyncio
import contextvars
import logging
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any, Self, TypeVar

T = TypeVar("T")


class DetachedRefused(RuntimeError):
    """The owner is closed or has as much running work as it may have. Nothing was started."""


class DetachedTooLong(TimeoutError):
    """The work used up its own time limit and was cancelled."""


@dataclass
class DetachedCounts:
    """What became of an owner's work. ``seconds`` is the running time of all ended work."""

    started: int = 0
    done: int = 0
    failed: int = 0
    too_long: int = 0
    cancelled: int = 0
    refused: int = 0
    seconds: float = 0.0


def _log(name: str, error: BaseException) -> None:
    logging.getLogger(__name__).error("detached work %s failed", name, exc_info=error)


class DetachedOwner:
    """Owns all work of one kind, for example "thumbnails": how much, how long, and until when.

    At most ``limit`` pieces run at a time, each for at most ``seconds``. ``on_error(name, error)``
    is called once for each piece that fails or takes too long, from the event loop; it must not
    block. Without it, errors are logged. For one event loop; not thread-safe.
    """

    def __init__(
        self,
        name: str,
        *,
        limit: int = 100,
        seconds: float = 300.0,
        on_error: Callable[[str, BaseException], object] = _log,
    ) -> None:
        if not name:
            raise ValueError("an owner needs a name")
        if limit < 1 or not seconds > 0:
            raise ValueError("limit must be at least 1 and seconds above 0")
        self.name = name
        self.counts = DetachedCounts()
        self._limit, self._seconds, self._on_error = limit, seconds, on_error
        self._running: dict[asyncio.Task[Any], float] = {}
        self._closed = False

    def __len__(self) -> int:
        """How many pieces of work are running."""
        return len(self._running)

    def _start(
        self,
        work: Callable[[], Awaitable[T]],
        context: contextvars.Context,
        seconds: float | None,
        name: str,
    ) -> asyncio.Task[T]:
        limit = self._seconds if seconds is None else seconds
        if not limit > 0:
            raise ValueError("seconds must be above 0")
        if self._closed or len(self._running) >= self._limit:
            self.counts.refused += 1
            why = "is closed" if self._closed else f"already has {self._limit} running"
            raise DetachedRefused(f"{self.name} {why}")

        async def limited() -> T:
            try:
                async with asyncio.timeout(limit) as timer:
                    return await work()
            except TimeoutError as error:
                if timer.expired():
                    raise DetachedTooLong(f"{self.name}: {name} took over {limit} s") from error
                raise

        loop = asyncio.get_running_loop()
        task = loop.create_task(limited(), name=f"{self.name}: {name}", context=context)
        self.counts.started += 1
        self._running[task] = loop.time()
        task.add_done_callback(self._ended, context=contextvars.Context())
        return task

    def _ended(self, task: asyncio.Task[Any]) -> None:
        self.counts.seconds += task.get_loop().time() - self._running.pop(task)
        if task.cancelled():
            self.counts.cancelled += 1
        elif (error := task.exception()) is None:
            self.counts.done += 1
        else:
            if isinstance(error, DetachedTooLong):
                self.counts.too_long += 1
            else:
                self.counts.failed += 1
            self._on_error(task.get_name(), error)

    async def aclose(self, *, finish: float = 0.0, grace: float = 5.0) -> int:
        """Start nothing more, let running work go on for ``finish`` seconds, then cancel the rest.

        Returns how many pieces were cancelled. Raises ``TimeoutError`` with their names if some
        have not ended ``grace`` seconds after that. If the caller is cancelled while it waits, the
        work is cancelled at once. Closing twice does no harm.
        """
        if finish < 0 or grace <= 0:
            raise ValueError("finish must not be negative and grace must be above 0")
        if asyncio.current_task() in self._running:
            raise RuntimeError("detached work cannot close its own owner and wait for itself")
        self._closed = True
        try:
            if self._running and finish:
                await asyncio.wait(self._running, timeout=finish)
        finally:
            left = list(self._running)
            for task in left:
                task.cancel()
        if left:
            _, stuck = await asyncio.wait(left, timeout=grace)
            if stuck:
                names = ", ".join(sorted(task.get_name() for task in stuck))
                raise TimeoutError(f"still running after their cancellation: {names}")
        return len(left)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()


def run_detached(
    work: Callable[[], Awaitable[T]],
    *,
    owner: DetachedOwner,
    keep: Iterable[contextvars.ContextVar[Any]] = (),
    seconds: float | None = None,
    name: str = "work",
) -> asyncio.Task[T]:
    """Start ``work()`` now, outside of the request that is running.

    The work sees the default of every context variable, except for those in ``keep``, whose present
    values it gets. It is limited to ``seconds`` seconds, or to what its owner allows, and goes on
    when the request ends or is cancelled. You may await the returned task, but you need not.

    Raises :class:`DetachedRefused` when the owner takes no more work; ``work`` is then not called.
    """
    context = contextvars.Context()
    for variable in keep:
        try:
            value = variable.get()
        except LookupError:  # neither set here nor with a default
            continue
        context.run(variable.set, value)
    return owner._start(work, context, seconds, name)
