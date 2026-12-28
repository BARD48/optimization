"""Keep heavy work off the event loop: a pool of its own, of the kind that fits the work.

While a coroutine hashes a file, every other task of the loop stands still. Which pool helps
depends on one question. Functions that release the interpreter lock (hashing, zlib, most work in C
on large buffers) run beside the loop in a thread. Pure Python does not: in a thread it still
fights the loop for the lock, so it needs a process.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import Executor, Future, ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import suppress
from contextvars import copy_context
from functools import partial
from multiprocessing import get_context
from typing import Any, Literal, ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


class HeavyPoolBusy(RuntimeError):
    """All workers are taken and as many callers wait as the pool allows."""


class HeavyPool:
    """``workers`` threads or processes for heavy work, and a limit on the callers that wait.

    Use one pool from one event loop. ``async with`` closes it without blocking the loop. Processes
    are started fresh ("spawn"), so functions, arguments and results must be picklable, and a script
    that makes such a pool needs ``if __name__ == "__main__":``.
    """

    def __init__(
        self, kind: Literal["thread", "process"], workers: int, *, max_waiting: int = 100
    ) -> None:
        if kind not in ("thread", "process"):
            raise ValueError(f"kind must be 'thread' or 'process', not {kind!r}")
        if workers < 1 or max_waiting < 0:
            raise ValueError("workers must be at least 1 and max_waiting not negative")
        self.kind = kind
        self.max_waiting = max_waiting
        self.waiting = 0
        self._free = asyncio.Semaphore(workers)
        self._executor: Executor
        if kind == "thread":
            self._executor = ThreadPoolExecutor(workers, thread_name_prefix="heavy")
        else:
            self._executor = ProcessPoolExecutor(workers, mp_context=get_context("spawn"))

    async def __aenter__(self) -> HeavyPool:
        return self

    async def __aexit__(self, *_: object) -> None:
        await asyncio.to_thread(self.close)

    def close(self) -> None:
        """Refuse new work and wait for what runs. Blocks: from a coroutine use ``async with``."""
        self._executor.shutdown(wait=True)


async def run_heavy(  # type: ignore[valid-type]  # a keyword between *args and **kwargs
    function: Callable[P, R],
    /,
    *args: P.args,
    pool: HeavyPool,
    **kwargs: P.kwargs,
) -> R:
    """``function(*args, **kwargs)`` in ``pool``, while the event loop goes on.

    Its error is raised here. Raises :class:`HeavyPoolBusy` at once if too many callers wait.

    Cancellation: a caller that still waits for a worker leaves, and its function never runs. A
    function that runs cannot be stopped: the caller is let go at once, the function finishes for
    nobody, and its worker counts as taken until then, so the limit stays true.
    """
    if pool._free.locked() and pool.waiting >= pool.max_waiting:
        raise HeavyPoolBusy(f"{pool.waiting} callers wait for a {pool.kind} already")
    pool.waiting += 1
    try:
        await pool._free.acquire()
    finally:
        pool.waiting -= 1
    call: Callable[[], R] = partial(function, *args, **kwargs)
    if pool.kind == "thread":
        call = partial(copy_context().run, call)  # context variables, as asyncio.to_thread does
    try:
        job = pool._executor.submit(call)
    except BaseException:
        pool._free.release()
        raise
    loop = asyncio.get_running_loop()
    ended = loop.create_future()

    def give_back() -> None:
        pool._free.release()  # before the caller goes on, who may want the place again at once
        if not ended.done():
            ended.set_result(None)

    def from_worker(_: Future[Any]) -> None:
        with suppress(RuntimeError):  # the loop is closed: nobody waits for the place any more
            loop.call_soon_threadsafe(give_back)

    job.add_done_callback(from_worker)  # the place belongs to the job, not to the caller
    try:
        await ended
    except asyncio.CancelledError:
        job.cancel()  # has an effect only if it has not begun
        raise
    return job.result()
