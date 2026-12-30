"""The usual way: a counter wherever one notices that a job has ended."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager

from velopt.concurrency.effect_reason.optimized import ENDS, CancelReason, JobCancelled


class ScatteredCounts:
    """The shutdown counts what it stops, and each job counts what it sees."""

    def __init__(self) -> None:
        self._counts = dict.fromkeys(ENDS, 0)
        self._tasks: set[asyncio.Task[object]] = set()
        self._stopping = False
        self.started = 0

    @property
    def counts(self) -> Mapping[str, int]:
        return dict(self._counts)

    @property
    def running(self) -> int:
        return len(self._tasks)

    @asynccontextmanager
    async def job(self, *, timeout: float | None = None) -> AsyncIterator[None]:
        if self._stopping:
            raise JobCancelled(CancelReason.SHUTDOWN)
        task = asyncio.current_task()
        assert task is not None
        self._tasks.add(task)
        self.started += 1
        try:
            async with asyncio.timeout(timeout):
                yield
            self._counts["done"] += 1
        except TimeoutError as error:  # the job's own time limit, or one from deep inside of it
            self._counts[CancelReason.DEADLINE.value] += 1
            raise JobCancelled(CancelReason.DEADLINE) from error
        except asyncio.CancelledError:  # the caller's, or that of the shutdown
            self._counts[CancelReason.CALLER.value] += 1
            raise
        except Exception:
            self._counts["failed"] += 1
            raise
        finally:
            self._tasks.discard(task)

    def shutdown(self) -> int:
        self._stopping = True
        for task in self._tasks:
            task.cancel()
        self._counts[CancelReason.SHUTDOWN.value] += len(self._tasks)
        return len(self._tasks)
