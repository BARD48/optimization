"""Reservations that grow while a job reads its input, without a deadlock.

A job that learns its size bit by bit can reserve the worst case at the start, which leaves most of
the budget idle, or ask for more as it goes and wait while holding what it has, which lets all jobs
block each other for ever. Here jobs ask as they go and wait when the budget is used up, with one
exception: the oldest holder never waits, and may go over the budget. So one job can always finish
and give its share back. At most ``budget + job_limit`` bytes are reserved at any moment.
"""

from __future__ import annotations

import asyncio
import threading
from collections import deque
from collections.abc import Callable
from types import TracebackType


class JobTooLarge(Exception):
    """One job asked for more than ``job_limit`` altogether."""


class BudgetTimeout(Exception):
    """There was no room within the time that the job was willing to wait."""


class _Waiter:
    __slots__ = ("amount", "granted", "job", "wake")

    def __init__(self, job: GrowingJob, amount: int, wake: Callable[[], None]) -> None:
        self.job, self.amount, self.wake = job, amount, wake
        self.granted = False


class GrowingBudget:
    """A budget of ``budget`` bytes for jobs that may each reserve up to ``job_limit``.

    Waiting jobs are served in the order in which they asked, and nobody overtakes the first one,
    except the oldest holder, which never waits. The oldest holder is the job whose present
    holdings began first. When it ends, the next one takes its place, and is woken if it waits.

    A job that holds bytes must not wait for another job of the same budget, or both may stand
    still. Safe to use from any number of threads and event loops at the same time.
    """

    def __init__(self, budget: int, *, job_limit: int) -> None:
        if budget < 1 or job_limit < 1:
            raise ValueError("budget and job_limit must be at least 1 byte")
        self.budget = budget
        self.job_limit = job_limit
        self.used = 0
        self.peak = 0
        self._holders: dict[GrowingJob, None] = {}  # in the order in which they began to hold
        self._queue: deque[_Waiter] = deque()
        self._lock = threading.Lock()

    @property
    def waiting(self) -> int:
        """How many requests are waiting."""
        return len(self._queue)

    def job(self) -> GrowingJob:
        """A job that holds nothing yet. Use it in a ``with`` or ``async with`` block."""
        return GrowingJob(self)

    def _grant(self, job: GrowingJob, amount: int) -> None:
        self.used += amount
        self.peak = max(self.peak, self.used)
        job.held += amount
        self._holders.setdefault(job)

    def _give_back(self, job: GrowingJob, amount: int) -> None:
        self.used -= amount
        job.held -= amount
        if not job.held:
            self._holders.pop(job, None)

    def _ask(
        self, job: GrowingJob, amount: int, wake: Callable[[], None], timeout: float | None
    ) -> _Waiter | None:
        """Grant at once (``None``), or join the queue."""
        if amount < 0 or (timeout is not None and timeout < 0):
            raise ValueError("amount and timeout must not be negative")
        with self._lock:
            if job._state != "open":
                raise RuntimeError("a job can grow only inside its block")
            if job._waiter is not None:
                raise RuntimeError("a job can wait for one request at a time")
            if job.held + amount > self.job_limit:
                raise JobTooLarge(f"{job.held + amount} bytes, one job may have {self.job_limit}")
            if not amount:
                return None
            oldest = next(iter(self._holders), None)
            free = oldest is None or self.used + amount <= self.budget
            if job is oldest or (not self._queue and free):
                self._grant(job, amount)
                return None
            if timeout == 0:
                raise BudgetTimeout(f"{amount} bytes are not free now")
            waiter = job._waiter = _Waiter(job, amount, wake)
            self._queue.append(waiter)
            return waiter

    def _admit(self) -> list[Callable[[], None]]:
        """Serve the oldest holder if it waits, then the front of the queue while it fits."""
        woken = []
        while self._queue:
            oldest = next(iter(self._holders), None)
            waiter = oldest._waiter if oldest and oldest._waiter else self._queue[0]
            allowed = oldest is None or waiter.job is oldest
            if not allowed and self.used + waiter.amount > self.budget:
                break
            self._queue.remove(waiter)
            waiter.job._waiter = None
            waiter.granted = True
            self._grant(waiter.job, waiter.amount)
            woken.append(waiter.wake)
        return woken

    def _take_back(self, waiter: _Waiter) -> None:
        """Undo a request whose caller gave up, also if it was granted in that very moment."""
        with self._lock:
            job = waiter.job
            if waiter.granted:
                if job._state == "open":
                    self._give_back(job, waiter.amount)
            elif job._waiter is waiter:
                self._queue.remove(waiter)
                job._waiter = None
            woken = self._admit()
        for wake in woken:
            wake()

    def _end(self, job: GrowingJob) -> None:
        with self._lock:
            job._state = "over"
            woken = []
            if job._waiter is not None:  # released by somebody else while it waited
                self._queue.remove(job._waiter)
                woken.append(job._waiter.wake)
                job._waiter = None
            self._give_back(job, job.held)
            woken += self._admit()
        for wake in woken:
            wake()


class GrowingJob:
    """One job's reservation. ``held`` is what it has now."""

    def __init__(self, budget: GrowingBudget) -> None:
        self.held = 0
        self._budget = budget
        self._state = "new"
        self._waiter: _Waiter | None = None

    def grow(self, amount: int, *, timeout: float | None = None) -> None:
        """Reserve ``amount`` more bytes, waiting in this thread if they are not free.

        Raises :class:`JobTooLarge` above ``job_limit`` (at once), :class:`BudgetTimeout` after
        ``timeout`` seconds (``0``: do not wait) and ``RuntimeError`` outside the block, for a
        second request while one waits, or if the job is released meanwhile. After any exception
        the job holds what it held before. In a coroutine use :meth:`agrow`.
        """
        ready = threading.Event()
        waiter = self._budget._ask(self, amount, ready.set, timeout)
        if waiter is None:
            return
        try:
            if not ready.wait(timeout):
                raise BudgetTimeout(f"{amount} bytes were not free within {timeout} s")
        except BaseException:
            self._budget._take_back(waiter)
            raise
        if not waiter.granted:
            raise RuntimeError("the job was released while it waited")

    async def agrow(self, amount: int, *, timeout: float | None = None) -> None:
        """Like :meth:`grow`, waiting in the event loop. Cancellation leaves ``held`` as before."""
        loop = asyncio.get_running_loop()
        ready = asyncio.Event()

        def wake() -> None:
            try:
                loop.call_soon_threadsafe(ready.set)
            except RuntimeError:  # the waiting job's loop is gone, and the job with it
                self.release()

        waiter = self._budget._ask(self, amount, wake, timeout)
        if waiter is None:
            return
        try:
            async with asyncio.timeout(timeout):
                await ready.wait()
        except TimeoutError:
            self._budget._take_back(waiter)
            raise BudgetTimeout(f"{amount} bytes were not free within {timeout} s") from None
        except BaseException:  # cancelled, perhaps in the very moment room was made
            self._budget._take_back(waiter)
            raise
        if not waiter.granted:
            raise RuntimeError("the job was released while it waited")

    def release(self) -> None:
        """Give everything back and end the job. Harmless when repeated."""
        self._budget._end(self)

    def __enter__(self) -> GrowingJob:
        if self._state != "new":
            raise RuntimeError("a job can be used only once")
        self._state = "open"
        return self

    async def __aenter__(self) -> GrowingJob:
        return self.__enter__()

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
