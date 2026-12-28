"""Know why jobs end, with figures that add up.

asyncio stops a job in one way only, whoever wants it: ``CancelledError``. So a caller that gave
up, a time limit and a shutdown look alike, and code that counts them in several places counts some
twice and some never. Here whoever stops a job notes the reason first, and the end is counted in
the one place that every job passes when it leaves.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from enum import Enum


class CancelReason(Enum):
    """Who stopped a job."""

    CALLER = "cancelled by caller"
    DEADLINE = "cancelled by deadline"
    SHUTDOWN = "cancelled by shutdown"


#: Every way in which a job can end, as it appears in ``JobEnds.counts``.
ENDS = ("done", "failed", *(reason.value for reason in CancelReason))


class JobCancelled(Exception):
    """The job was stopped by its deadline or a shutdown; ``reason`` says by which."""

    def __init__(self, reason: CancelReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


class _Job:
    def __init__(self, task: asyncio.Task[object]) -> None:
        self.task = task
        self.cancels_before = task.cancelling()
        self.reason: CancelReason | None = None
        self.asked = False  # whether we have cancelled the task
        self.over = False

    def stop(self, reason: CancelReason) -> None:
        if self.reason is not None:
            return  # the first one is the reason; this one came too late
        self.reason = reason
        loop = self.task.get_loop()
        if asyncio.current_task(loop) is self.task:
            # A job that stops itself is cancelled where it waits next, or not at all if it ends
            # first. Cancelling it now could hit the code after the job.
            loop.call_soon(self._cancel)
        else:
            self._cancel()

    def _cancel(self) -> None:
        if not self.over:
            self.asked = True
            self.task.cancel()

    def cancelled_by_others(self) -> bool:
        return self.task.cancelling() - self.asked > self.cancels_before


class JobEnds:
    """Runs the bodies of ``async with ends.job():`` and counts how each of them ended.

    ``started`` is always the number of running jobs plus the sum of ``counts``. For the tasks of
    one event loop; not thread-safe.
    """

    def __init__(self) -> None:
        self._counts = dict.fromkeys(ENDS, 0)
        self._jobs: set[_Job] = set()
        self._stopping = False
        self.started = 0

    @property
    def counts(self) -> Mapping[str, int]:
        """How many jobs ended in each way of :data:`ENDS`. A copy."""
        return dict(self._counts)

    @property
    def running(self) -> int:
        return len(self._jobs)

    @asynccontextmanager
    async def job(self, *, timeout: float | None = None) -> AsyncIterator[None]:
        """Count the block as one job, and stop it after ``timeout`` seconds.

        What counts is how the block ended, not what was asked of it: a job that finishes in spite
        of a cancellation is done, and one whose cleanup raises an error has failed. If a deadline
        and a shutdown meet, the first one is the reason.

        Raises :class:`JobCancelled` for a deadline or a shutdown. A cancellation by anybody else
        counts as the caller's and stays a ``CancelledError``. If nobody has cancelled the job, and
        only something it awaited was cancelled, it has failed. After :meth:`shutdown` no job
        starts: ``JobCancelled`` is raised at once and nothing is counted.
        """
        if timeout is not None and not timeout >= 0:
            raise ValueError("timeout must not be negative")
        task = asyncio.current_task()
        if task is None:
            raise RuntimeError("a job needs a task to run in")
        if self._stopping:
            raise JobCancelled(CancelReason.SHUTDOWN)
        job, timer = _Job(task), None
        if timeout is not None:
            loop = asyncio.get_running_loop()
            timer = loop.call_later(timeout, job.stop, CancelReason.DEADLINE)
        self._jobs.add(job)
        self.started += 1
        end = "failed"
        try:
            yield
            end = "done"
        except asyncio.CancelledError as error:
            others = job.cancelled_by_others()
            if job.reason is not None:
                end = job.reason.value
                if not others:  # else the cancellation of the caller has to go on
                    raise JobCancelled(job.reason) from error
            elif others:
                end = CancelReason.CALLER.value
            raise
        finally:
            if timer is not None:
                timer.cancel()
            job.over = True
            if job.asked:
                task.uncancel()  # takes our own request back, and no other
            self._jobs.discard(job)
            self._counts[end] += 1

    def shutdown(self) -> int:
        """Stop all running jobs and let no new one start. Returns how many were asked to stop.

        Does not wait: ``running`` falls to 0 when the jobs have ended.
        """
        self._stopping = True
        asked = [job for job in self._jobs if job.reason is None]
        for job in asked:
            job.stop(CancelReason.SHUTDOWN)
        return len(asked)
