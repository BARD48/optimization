"""An owner for tasks that nobody awaits.

The event loop keeps only a weak reference to a task, reports a failure late or never, and says
nothing about tasks that are still running when the work around them has ended. The owner takes
care of all three.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from typing import Any, Self, TypeVar

T = TypeVar("T")
OnError = Callable[["asyncio.Task[Any]", BaseException], None]


class OwnerClosed(RuntimeError):
    """The owner is closed and starts nothing any more."""


class TooManyTasks(RuntimeError):
    """The owner already has as many running tasks as it may."""


class TasksStuck(RuntimeError):
    """Some tasks ignored two cancellations. They are in ``tasks``."""

    def __init__(self, tasks: list[asyncio.Task[Any]]) -> None:
        super().__init__(f"still running: {', '.join(task.get_name() for task in tasks)}")
        self.tasks = tasks


def _log(task: asyncio.Task[Any], error: BaseException) -> None:
    logging.getLogger(__name__).error("task %s failed", task.get_name(), exc_info=error)


class TaskOwner:
    """Starts background tasks and ends all of them when it is closed.

    ``on_error(task, error)`` is called once for each task that fails, from the event loop; it must
    not block. Without it, failures go to this module's logger. A cancelled task is no failure.
    Use it on one event loop; it is not thread-safe.
    """

    def __init__(
        self, *, limit: int = 1000, on_error: OnError | None = None, grace: float = 5.0
    ) -> None:
        """At most ``limit`` tasks run at a time. ``grace``: seconds for a cleanup on closing."""
        if limit < 1 or grace <= 0:
            raise ValueError("limit must be at least 1 and grace positive")
        self._limit = limit
        self._on_error = on_error or _log
        self._grace = grace
        self._tasks: set[asyncio.Task[Any]] = set()
        self._closed = False

    def __len__(self) -> int:
        """How many tasks are running."""
        return len(self._tasks)

    def start(self, work: Coroutine[Any, Any, T], *, name: str | None = None) -> asyncio.Task[T]:
        """Start ``work`` now. You may await or cancel the task, but you need not keep it.

        Raises :class:`OwnerClosed` or :class:`TooManyTasks`; ``work`` is then closed unused.
        """
        if self._closed or len(self._tasks) >= self._limit:
            work.close()
            if self._closed:
                raise OwnerClosed("the owner of this task is closed")
            raise TooManyTasks(f"{self._limit} tasks are already running")
        task = asyncio.get_running_loop().create_task(work, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._ended)
        return task

    def _ended(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (error := task.exception()) is not None:
            self._on_error(task, error)

    async def aclose(self) -> None:
        """Refuse new tasks, cancel the running ones and wait for their cleanup.

        After ``grace`` seconds those left are cancelled a second time, and after ``grace`` more
        :class:`TasksStuck` names what is still running. A cancellation of the caller is held back
        until then. Closing twice, also at the same time, does no harm.
        """
        if asyncio.current_task() in self._tasks:
            raise RuntimeError("a task cannot close its own owner and wait for itself")
        self._closed = True
        loop = asyncio.get_running_loop()
        held_back: asyncio.CancelledError | None = None
        for number in range(2):
            for task in list(self._tasks):
                if number or not task.cancelling():
                    task.cancel()
            end = loop.time() + self._grace
            while self._tasks and (left := end - loop.time()) > 0:
                try:
                    await asyncio.wait(self._tasks, timeout=left)
                except asyncio.CancelledError as error:
                    held_back = error
        stuck = TasksStuck(list(self._tasks)) if self._tasks else None
        if held_back is not None:
            raise held_back from stuck
        if stuck is not None:
            raise stuck

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()
