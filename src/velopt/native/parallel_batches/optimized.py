"""CPU work in several threads, but only where threads can really work at the same time.

Threads that run Python code take turns: the interpreter lock lets one of them run. A thread inside
compiled code that has released the lock is out of that queue, so several of them use several cores.
Without such code, threads only add their cost, and the work is done in a row instead.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import TypeVar

B = TypeVar("B")
R = TypeVar("R")

_MOST_WORKERS = 32


class BatchError(RuntimeError):
    """One batch failed. ``index`` is its place; ``__cause__`` is the exception it raised."""

    def __init__(self, index: int, cause: BaseException):
        super().__init__(f"batch {index}: {type(cause).__name__}: {cause}")
        self.index = index


def map_batches(
    native: Callable[[B], R | None] | None,
    python: Callable[[B], R],
    batches: Iterable[B],
    *,
    workers: int | None = None,
) -> list[R]:
    """Return the answer for each batch, in the order of the batches.

    ``native(batch)`` is a function that spends its time without the interpreter lock, or ``None``
    where it does not exist. It returns ``None`` to decline a batch. ``python(batch)`` answers
    declined batches, and all batches if there is no ``native``; it runs in the calling thread, one
    batch after the other.

    At most ``workers`` threads run at a time, and never more than there are batches. The default is
    the number of cores this process may use, at most 32. With one worker no thread is started.

    If a batch fails, :class:`BatchError` is raised for the first one in order. Batches that have
    not started are dropped; those that are running are waited for, because compiled code cannot be
    interrupted. The same holds for ``KeyboardInterrupt``. No thread is left behind.

    The answers of all batches are held until the last is there. On an event loop, call this in a
    thread.
    """
    if workers is not None and (type(workers) is not int or workers < 1):
        raise ValueError(f"workers must be None or an int of at least 1, not {workers!r}")
    waiting = list(batches)
    threads = min(workers or min(_cores(), _MOST_WORKERS), len(waiting))
    if native is None or threads <= 1:
        return [_answer(index, native, python, batch) for index, batch in enumerate(waiting)]
    pool = ThreadPoolExecutor(threads, thread_name_prefix="map_batches")
    try:
        futures = [pool.submit(native, batch) for batch in waiting]
        return [
            _answer(index, _result_of(future), python, batch)
            for index, (future, batch) in enumerate(zip(futures, waiting, strict=True))
        ]
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def _result_of(future: Future[R | None]) -> Callable[[object], R | None]:
    return lambda _: future.result()


def _answer(
    index: int, native: Callable[[B], R | None] | None, python: Callable[[B], R], batch: B
) -> R:
    try:
        answer = None if native is None else native(batch)
        return python(batch) if answer is None else answer
    except Exception as error:
        raise BatchError(index, error) from error


def _cores() -> int:
    """Cores this process may use, which can be fewer than the machine has."""
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    return os.cpu_count() or 1
