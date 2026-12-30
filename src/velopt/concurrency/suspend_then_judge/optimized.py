"""Suspend output at the first sign that it may be unwanted; cancel only after confirmation.

A weak, early signal comes long before a reliable judgement. Cancelling on the signal destroys
wanted work; waiting for the judgement goes on delivering output that nobody wants. So delivery
stops at once, at an exact position, while the judge looks. Confirmed: the output is cancelled.
Rejected, too late or failed: delivery goes on where it stopped.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

E = TypeVar("E")
T = TypeVar("T")
_END: Any = object()


@dataclass
class SuspendCounts:
    """``confirmed``, ``rejected``, ``late`` and ``failed`` count the questions by their end."""

    suspended: int = 0
    confirmed: int = 0
    rejected: int = 0
    late: int = 0
    failed: int = 0
    withdrawn: int = 0


class SuspendThenJudge(Generic[E]):
    """For one output: read it through :meth:`deliver` and report signals with :meth:`signal`.

    ``judge(evidence)`` returns ``True`` if the output is no longer wanted; anything else keeps
    it. One question gets ``limit`` seconds. While the output is suspended and the evidence grew
    during a question that did not confirm, the longer evidence is judged, up to ``rounds``
    questions for one signal. So one suspension lasts at most ``rounds * limit`` seconds (in
    cooperative code). After ``rounds`` questions further calls of ``signal`` are ignored until
    :meth:`end_signal` says that this signal is over.

    Confirmation is the only way to cancel: delivery ends and the source is closed. For one event
    loop; not thread-safe.
    """

    def __init__(
        self,
        judge: Callable[[E], Awaitable[bool]],
        *,
        limit: float = 1.0,
        rounds: int = 2,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        if not limit > 0 or rounds < 1:
            raise ValueError("limit must be above 0 and rounds at least 1")
        self._judge, self._limit, self._rounds, self._sleep = judge, limit, rounds, sleep
        self._running = asyncio.Event()
        self._running.set()
        self._stop = asyncio.Event()
        self._judging: asyncio.Task[None] | None = None
        self._dropped: set[asyncio.Task[Any]] = set()
        self._evidence: E
        self._version = 0
        self._asked = 0
        self._signal_over = True
        self._started = False
        self._over = False
        self.counts = SuspendCounts()

    @property
    def suspended(self) -> bool:
        return not self._running.is_set()

    @property
    def cancelled(self) -> bool:
        """Whether the judge confirmed that the output is not wanted."""
        return self._stop.is_set()

    def signal(self, evidence: E) -> bool:
        """A sign that the output may be unwanted, or more evidence for the present one.

        Suspends delivery at once and returns whether it is suspended. ``False`` also when the
        output has ended or been cancelled, or when this signal has used all its questions.
        """
        if self._over or self.cancelled:
            return False
        if self._signal_over:
            self._signal_over = False
            if not self.suspended:
                self._asked = 0
        self._evidence = evidence
        self._version += 1
        if self._judging is None:
            if self._asked >= self._rounds:
                return False
            self.counts.suspended += 1
            self._running.clear()
            self._judging = asyncio.get_running_loop().create_task(self._examine())
        return True

    def end_signal(self) -> None:
        """This signal has stopped. A running question still counts: a short signal can be real."""
        self._signal_over = True

    def withdraw(self) -> None:
        """The signal was a false alarm: go on at once and ignore the running question."""
        self._signal_over = True
        if self._judging is not None:
            self.counts.withdrawn += 1
            self._drop(self._judging)
            self._resume()

    async def deliver(self, source: AsyncIterable[T]) -> AsyncGenerator[T, None]:
        """Yield the items of ``source`` in order, none while suspended and none after a cancel.

        Nothing is read ahead: no new read starts while suspended. An item whose read was under
        way is held and delivered on resume; the end and an error that such a read brings are
        passed on at once and end the matter. When this generator ends, the source is closed and
        the judge is cancelled; use ``contextlib.aclosing`` so that this happens at once.
        """
        if self._started:
            raise RuntimeError("one SuspendThenJudge is for one output")
        self._started = True
        items = aiter(source)
        read: asyncio.Task[T] | None = None
        stop = asyncio.create_task(self._stop.wait())
        try:
            while await self._may_go_on():
                read = asyncio.create_task(_next(items))
                await asyncio.wait({read, stop}, return_when=asyncio.FIRST_COMPLETED)
                if self.cancelled:
                    return
                item = read.result()
                if item is _END or not await self._may_go_on():
                    return
                yield item
        finally:
            self._over = True
            self._drop(stop)
            if self._judging is not None:
                self._drop(self._judging)
                self._resume()
            if read is not None:
                read.cancel()
                self._dropped.add(read)
            if self._dropped:
                await asyncio.gather(*self._dropped, return_exceptions=True)
            close = getattr(items, "aclose", None)
            if close is not None:
                await close()

    async def _may_go_on(self) -> bool:
        # A new signal can arrive between the wake-up and this task running again.
        while not self._running.is_set():
            await self._running.wait()
        return not self.cancelled

    async def _examine(self) -> None:
        while True:
            self._asked += 1
            version = self._version
            if await self._ask(self._evidence):
                self._stop.set()
                break
            if self._version == version or self._asked >= self._rounds:
                break
        self._resume()

    async def _ask(self, evidence: E) -> bool:
        async def question() -> bool:
            return await self._judge(evidence)

        async def clock() -> None:
            await self._sleep(self._limit)

        answer = asyncio.create_task(question())
        timer = asyncio.create_task(clock())
        try:
            await asyncio.wait({answer, timer}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            self._drop(timer)
            if not answer.done():
                self._drop(answer)
        if not answer.done():
            self.counts.late += 1
            return False
        error = None if answer.cancelled() else answer.exception()
        if answer.cancelled() or error is not None:
            self.counts.failed += 1
            logging.getLogger(__name__).warning("the judge failed: %r", error)
            return False
        if answer.result() is True:
            self.counts.confirmed += 1
            return True
        self.counts.rejected += 1
        return False

    def _resume(self) -> None:
        self._judging = None
        self._running.set()

    def _drop(self, task: asyncio.Task[Any]) -> None:
        """Cancel without waiting, so that a slow cleanup does not lengthen the pause."""
        if not task.done():
            task.cancel()
            self._dropped.add(task)
            task.add_done_callback(self._dropped.discard)


async def _next(items: AsyncIterator[T]) -> T:
    """The next item or ``_END``, because a task cannot end with ``StopAsyncIteration``."""
    try:
        return await anext(items)
    except StopAsyncIteration:
        return _END  # type: ignore[no-any-return]
