"""One memory budget for all large jobs of a process.

A limit on the number of jobs says nothing about memory: four small files are harmless, four large
ones are not. Here each job says how many bytes it expects to need. It starts when that many are
free, in the order of arrival, or is refused. Threads and event loops can share one budget.
"""

from __future__ import annotations

import asyncio
import threading
from collections import deque
from collections.abc import Callable
from types import TracebackType


class BudgetFull(Exception):
    """There is no room now, in time, or in the queue."""


class MemoryBudget:
    """At most ``limit`` bytes are reserved at any moment; ``peak`` is the most there ever were.

    ``max_waiting`` limits the queue: with that many jobs waiting, the next one is refused.
    A job that expects more than the whole budget is not refused; it waits until nothing else is
    reserved and then runs alone, with the whole budget as its share.

    Safe to use from any number of threads and event loops at the same time.
    """

    def __init__(self, limit: int, *, max_waiting: int | None = None) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1 byte")
        if max_waiting is not None and max_waiting < 0:
            raise ValueError("max_waiting must not be negative")
        self.limit = limit
        self.max_waiting = max_waiting
        self.used = 0
        self.peak = 0
        self._queue: deque[Reservation] = deque()
        self._lock = threading.Lock()

    @property
    def waiting(self) -> int:
        """How many jobs are in the queue."""
        return len(self._queue)

    def reserve(self, amount: int, *, timeout: float | None = None) -> Reservation:
        """Reserve ``amount`` bytes for the length of a ``with`` or ``async with`` block.

        Entering the block waits for room, at most ``timeout`` seconds (``0``: not at all), and
        raises :class:`BudgetFull` when there is none. Leaving the block, in whatever way, gives
        the bytes back.
        """
        if amount < 0:
            raise ValueError("amount must not be negative")
        if timeout is not None and timeout < 0:
            raise ValueError("timeout must not be negative")
        return Reservation(self, amount, timeout)

    def _grant(self, job: Reservation) -> None:
        job._state = "held"
        self.used += job._share
        self.peak = max(self.peak, self.used)

    def _ask(self, job: Reservation, wake: Callable[[], None]) -> bool:
        """Grant at once (``True``) or put the job in the queue (``False``)."""
        with self._lock:
            if job._state != "new":
                raise RuntimeError("a reservation can be used only once")
            if not self._queue and job._share <= self.limit - self.used:
                self._grant(job)
                return True
            if job._timeout == 0:
                raise BudgetFull(f"{job.amount} bytes are not free now")
            if self.max_waiting is not None and len(self._queue) >= self.max_waiting:
                raise BudgetFull(f"{len(self._queue)} jobs are already waiting")
            job._state, job._wake = "waiting", wake
            self._queue.append(job)
            return False

    def _admit(self) -> list[Callable[[], None]]:
        """Let in the front of the queue while it fits. Nobody overtakes the first one."""
        woken = []
        while self._queue and self._queue[0]._share <= self.limit - self.used:
            job = self._queue.popleft()
            self._grant(job)
            woken.append(job._wake)
        return woken

    def _leave(self, job: Reservation) -> None:
        with self._lock:
            if job._state == "held":
                self.used -= job._share
            elif job._state == "waiting":
                self._queue.remove(job)
            job._state = "over"
            woken = self._admit()
        for wake in woken:
            wake()

    def _resize(self, job: Reservation, amount: int) -> None:
        share = min(amount, self.limit)
        with self._lock:
            if job._state != "held":
                raise RuntimeError("only a reservation that is held can be resized")
            if share - job._share > self.limit - self.used:
                raise BudgetFull(f"{amount} bytes are not free now")
            self.used += share - job._share
            self.peak = max(self.peak, self.used)
            job.amount, job._share = amount, share
            woken = self._admit()
        for wake in woken:
            wake()


class Reservation:
    """A job's share of a :class:`MemoryBudget`. Enter it once, with ``with`` or ``async with``."""

    def __init__(self, budget: MemoryBudget, amount: int, timeout: float | None) -> None:
        self.amount = amount
        self._budget = budget
        self._share = min(amount, budget.limit)
        self._timeout = timeout
        self._state = "new"
        self._wake: Callable[[], None] = lambda: None

    def resize(self, amount: int) -> None:
        """Correct the estimate once the real size is known.

        A smaller amount lets waiting jobs in at once. A larger one is taken only if it is free
        now: a job that waited while holding its first share could wait for another that does the
        same. If it is not free, :class:`BudgetFull` is raised and the reservation stays as it was;
        leave the block and reserve the larger amount from the start.
        """
        if amount < 0:
            raise ValueError("amount must not be negative")
        self._budget._resize(self, amount)

    def release(self) -> None:
        """Give the bytes back, or stop waiting for them. Harmless when repeated."""
        self._budget._leave(self)

    def __enter__(self) -> Reservation:
        ready = threading.Event()
        if not self._budget._ask(self, ready.set):
            in_time = False
            try:
                in_time = ready.wait(self._timeout)
            finally:
                if not in_time:
                    self.release()
            if not in_time:
                raise BudgetFull(f"{self.amount} bytes were not free within {self._timeout} s")
        return self

    async def __aenter__(self) -> Reservation:
        loop = asyncio.get_running_loop()
        ready = asyncio.Event()

        def wake() -> None:
            try:
                loop.call_soon_threadsafe(ready.set)
            except RuntimeError:  # the waiting job's loop is gone, and the job with it
                self.release()

        if not self._budget._ask(self, wake):
            try:
                async with asyncio.timeout(self._timeout):
                    await ready.wait()
            except TimeoutError:
                self.release()
                message = f"{self.amount} bytes were not free within {self._timeout} s"
                raise BudgetFull(message) from None
            except BaseException:  # cancelled, perhaps in the very moment room was made
                self.release()
                raise
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.release()

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.release()
