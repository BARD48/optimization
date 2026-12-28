"""A thread pool with a limit on what waits, not only on what runs.

``ThreadPoolExecutor`` limits its threads, but its queue has no end: a producer that is faster than
the workers fills memory with work and with everything that work refers to. Here ``submit`` waits
for a place, or says at once that there is none, so the producer feels the speed of the workers.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Executor, Future, ThreadPoolExecutor
from functools import partial
from threading import Condition
from typing import Any, ParamSpec, TypeVar

P = ParamSpec("P")
T = TypeVar("T")


class Busy(RuntimeError):
    """Every worker is taken, every waiting place too, and none was freed in time."""


class BoundedExecutor(Executor):
    """At most ``max_workers`` jobs run and at most ``max_waiting`` more wait for a thread.

    ``timeout`` is how long ``submit`` may block for a place: ``None`` for ever, ``0`` not at all.
    A place is given back when a job ends, fails, or is cancelled while it waits, and before its
    future is done: whoever saw a result can submit again at once.

    All methods may be called from any thread. ``submit`` blocks, so do not call it on an event
    loop unless ``timeout`` is 0. A job must not submit to its own pool and wait for the answer: as
    with every pool of limited size, all workers could end up waiting for each other.
    """

    def __init__(
        self,
        max_workers: int,
        max_waiting: int = 0,
        *,
        timeout: float | None = None,
        thread_name_prefix: str = "bounded",
    ) -> None:
        if max_workers < 1:
            raise ValueError("max_workers must be at least 1")
        if max_waiting < 0:
            raise ValueError("max_waiting must not be negative")
        if timeout is not None and timeout < 0:
            raise ValueError("timeout must not be negative")
        self.max_workers = max_workers
        self.max_waiting = max_waiting
        self._timeout = timeout
        self._room = Condition()  # guards everything below; notified when a place is freed
        self._waiting: dict[Future[Any], Callable[[], Any]] = {}  # in order of arrival
        self._running = 0
        self._runners = 0
        self._closed = False
        self._peak = 0
        # Holds only runners, never jobs, so its own endless queue stays as short as max_workers.
        self._threads = ThreadPoolExecutor(max_workers, thread_name_prefix)

    @property
    def peak_waiting(self) -> int:
        """The most jobs that ever waited at the same time beyond what the workers can hold."""
        return self._peak

    def submit(self, fn: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> Future[T]:
        """Queue ``fn(*args, **kwargs)``. Raises :class:`Busy` when no place is freed in time."""
        return self._submit(partial(fn, *args, **kwargs), self._timeout)

    def map(
        self,
        fn: Callable[..., T],
        *iterables: Iterable[Any],
        timeout: float | None = None,
        chunksize: int = 1,
    ) -> Iterator[T]:
        """Like ``map``, in order, but the inputs are read only as fast as results are taken.

        At most ``max_workers + max_waiting`` inputs are ahead of the consumer. Nothing starts
        before the first result is asked for. The first failure is raised in its place; what still
        waits then is cancelled, as it is when the iterator is closed. ``timeout`` counts from the
        first request to each result, and :class:`TimeoutError` ends the iteration. ``chunksize``
        has no effect on threads.
        """
        ahead: deque[Future[T]] = deque()
        end = None if timeout is None else time.monotonic() + timeout
        inputs = zip(*iterables, strict=False)
        try:
            for arguments in inputs:
                try:
                    ahead.append(self._submit(partial(fn, *arguments), _left(end)))
                except Busy:
                    raise TimeoutError("no place was freed in time") from None
                if len(ahead) == self.max_workers + self.max_waiting:
                    yield _take(ahead, end)
            while ahead:
                yield _take(ahead, end)
        finally:
            while ahead:
                ahead.pop().cancel()

    def shutdown(self, wait: bool = True, *, cancel_futures: bool = False) -> None:
        """Refuse new jobs, also from callers now waiting for a place. Accepted jobs still run,
        unless ``cancel_futures``. With ``wait``, return when the last one has ended."""
        with self._room:
            self._closed = True
            self._room.notify_all()
            leftover = list(self._waiting) if cancel_futures else []
        for future in leftover:
            future.cancel()
        self._threads.shutdown(wait=wait)

    def _submit(self, call: Callable[[], T], timeout: float | None) -> Future[T]:
        future: Future[T] = Future()
        capacity = self.max_workers + self.max_waiting
        with self._room:
            free = self._room.wait_for(
                lambda: self._closed or self._running + len(self._waiting) < capacity, timeout
            )
            if self._closed:
                raise RuntimeError("cannot submit after shutdown")
            if not free:
                raise Busy(f"{self.max_workers} jobs run and {self.max_waiting} wait already")
            if self._runners < self.max_workers:
                self._threads.submit(self._drain)
                self._runners += 1
            self._waiting[future] = call
            pending = self._running + len(self._waiting)
            self._peak = max(self._peak, pending - self.max_workers)
        future.add_done_callback(self._withdraw)
        return future

    def _withdraw(self, future: Future[Any]) -> None:
        """Runs when any future is done; only one cancelled while waiting is still in the queue."""
        with self._room:
            if self._waiting.pop(future, None) is None:
                return
            self._room.notify()
        future.set_running_or_notify_cancel()  # tells concurrent.futures.wait that it is over

    def _drain(self) -> None:
        """One runner: works until the queue is empty, then hands its thread back."""
        while True:
            with self._room:
                if not self._waiting:
                    self._runners -= 1
                    return
                future = next(iter(self._waiting))
                call = self._waiting.pop(future)
                self._running += 1
            self._run(future, call)
            del future, call  # an idle worker must not keep the last job's data alive

    def _run(self, future: Future[Any], call: Callable[[], Any]) -> None:
        if not future.set_running_or_notify_cancel():
            self._free()
            return
        try:
            result = call()
        except BaseException as error:
            self._free()
            future.set_exception(error)
            del future  # the error's traceback holds this frame: do not close the circle
        else:
            self._free()
            future.set_result(result)

    def _free(self) -> None:
        with self._room:
            self._running -= 1
            self._room.notify()


def _left(end: float | None) -> float | None:
    return None if end is None else max(0.0, end - time.monotonic())


def _take(ahead: deque[Future[T]], end: float | None) -> T:
    """The oldest result. If it fails or is late, its future stays, to be cancelled."""
    result = ahead[0].result(_left(end))
    ahead.popleft()
    return result
