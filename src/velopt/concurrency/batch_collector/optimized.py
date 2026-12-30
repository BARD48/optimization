"""Collect single requests for a moment and answer them with one call."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from functools import partial
from typing import Any, Generic, Self, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class BatchCollector(Generic[K, V]):
    """``await collector.get(item)`` for one item; ``call(items)`` runs for many at once.

    The first item opens a batch. It is sent after ``window`` seconds or as soon as it has
    ``max_items``. ``call`` returns one result for each item, in the same order; a result that is
    an exception is raised to the caller of that item alone. If ``call`` itself fails, all callers
    of the batch get its error.

    Batches may overlap. For one event loop; it is not thread-safe.
    """

    def __init__(
        self,
        call: Callable[[list[K]], Awaitable[Sequence[V | BaseException]]],
        *,
        max_items: int = 100,
        window: float = 0.005,
    ) -> None:
        if max_items < 1 or window < 0:
            raise ValueError("max_items must be at least 1 and window not negative")
        self._call, self._max_items, self._window = call, max_items, window
        self._waiting: list[tuple[K, asyncio.Future[V]]] = []
        self._timer: asyncio.TimerHandle | None = None
        self._calls: set[asyncio.Task[Any]] = set()
        self._closed = False

    async def get(self, item: K) -> V:
        """The result for ``item``. ``RuntimeError`` once closed.

        A caller that is cancelled before its batch is sent takes its item with it. Later the call
        goes on for the others.
        """
        if self._closed:
            raise RuntimeError("closed")
        loop = asyncio.get_running_loop()
        outcome: asyncio.Future[V] = loop.create_future()
        self._waiting.append((item, outcome))
        if len(self._waiting) >= self._max_items:
            self._send()
        elif self._timer is None:
            self._timer = loop.call_later(self._window, self._send)
        return await outcome

    def _send(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        batch = [(item, outcome) for item, outcome in self._waiting if not outcome.done()]
        self._waiting = []
        if batch:
            work = self._ask([item for item, _ in batch])
            task = asyncio.get_running_loop().create_task(work)
            self._calls.add(task)
            task.add_done_callback(partial(self._hand_out, [outcome for _, outcome in batch]))

    async def _ask(self, items: list[K]) -> Sequence[V | BaseException]:
        results = await self._call(items)
        if len(results) != len(items):
            raise ValueError(f"the call returned {len(results)} results for {len(items)} items")
        return results

    def _hand_out(self, outcomes: list[asyncio.Future[V]], task: asyncio.Task[Any]) -> None:
        """Runs whenever a call has ended, in whatever way, so no caller can wait for ever."""
        self._calls.discard(task)
        error = RuntimeError("the batch was cancelled") if task.cancelled() else task.exception()
        results = [error] * len(outcomes) if error is not None else task.result()
        for outcome, result in zip(outcomes, results, strict=True):
            if outcome.done():
                continue  # this caller was cancelled
            if isinstance(result, BaseException):
                outcome.set_exception(result)
            else:
                outcome.set_result(result)

    async def aclose(self) -> None:
        """Take no more items, send what is waiting, and wait until every call has ended.

        If the caller is cancelled, the running calls are cancelled and waited for.
        """
        self._closed = True
        self._send()
        held_back = None
        while self._calls:
            try:
                await asyncio.wait(self._calls)
            except asyncio.CancelledError as error:
                if held_back is None:
                    for task in self._calls:
                        task.cancel()
                held_back = error
        if held_back is not None:
            raise held_back

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()
