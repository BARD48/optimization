"""One thread that owns a library which must not be used from several threads.

A lock around each call keeps calls apart, but every call still comes from another thread, and
opening and closing are easily forgotten when a caller leaves in the middle. Here one thread runs
every call, one after another in the order they were made, and closes what it has opened.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager, contextmanager
from typing import Any, ParamSpec, TypeVar

P = ParamSpec("P")
T = TypeVar("T")


class OwnerThread:
    """Runs all calls to a library in one thread, for callers in threads and in event loops.

    Calls never overlap and run in the order they were made. A call that is made from the owner
    thread itself runs at once. Things opened with :meth:`opened` or :meth:`opened_async` are
    closed in the owner thread in every case: at the end of the block, after an error, when the
    caller is cancelled while the thing is still being opened, and at the latest by :meth:`stop`.
    """

    def __init__(self, name: str = "owner") -> None:
        self._thread = ThreadPoolExecutor(1, thread_name_prefix=name)
        self._guard = threading.Lock()  # so that nothing is queued behind the last clean-up
        self._stopped = False
        self._ident: int | None = None
        # Used by the owner thread only: what is open, and errors of closes nobody waited for.
        self._open: dict[object, tuple[Any, Callable[[Any], object]]] = {}
        self._errors: list[Exception] = []

    def __enter__(self) -> OwnerThread:
        return self

    def __exit__(self, *_: object) -> None:
        self.stop()

    def submit(self, function: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> Future[T]:
        """Queue a call. Cancelling its future before it runs withdraws it."""
        with self._guard:
            if self._stopped:
                raise RuntimeError("the owner thread is stopped")
            return self._thread.submit(self._run, function, *args, **kwargs)

    def call(self, function: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> T:
        """Call from any thread and wait for the result. Blocks: not for an event loop."""
        if threading.get_ident() == self._ident:
            return function(*args, **kwargs)
        return self.submit(function, *args, **kwargs).result()

    async def call_async(self, function: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> T:
        """Call from an event loop. When cancelled, a call that has not begun is withdrawn; one
        that runs is left to finish, and its result is dropped."""
        return await asyncio.wrap_future(self.submit(function, *args, **kwargs))

    @contextmanager
    def opened(self, open_: Callable[[], T], close: Callable[[T], object]) -> Iterator[T]:
        """What ``open_()`` returns, closed with ``close(thing)`` after the ``with`` block.

        Use the thing only through :meth:`call`.
        """
        key = object()
        try:
            yield self.call(self._open_one, key, open_, close)
        finally:
            if threading.get_ident() == self._ident:
                self._close_one(key)
            elif closing := self._later(self._close_one, key):
                closing.result()

    @asynccontextmanager
    async def opened_async(
        self, open_: Callable[[], T], close: Callable[[T], object]
    ) -> AsyncIterator[T]:
        """The same for an event loop. A caller that is cancelled while ``open_`` runs leaves at
        once, and the thing is closed as soon as it is open."""
        key = object()
        try:
            thing = await self.call_async(self._open_one, key, open_, close)
        except BaseException:
            self._later(self._close_unwatched, key)
            raise
        try:
            yield thing
        finally:
            if closing := self._later(self._close_one, key):
                await asyncio.shield(asyncio.wrap_future(closing))  # queued for good

    def stop(self) -> None:
        """Refuse new calls, finish the queued ones, close what is still open, end the thread.

        Blocks until then, so call it with ``asyncio.to_thread`` from an event loop. If a close
        fails here, or failed earlier with nobody to tell, the others are closed nevertheless and
        the first such error is raised.
        """
        if threading.get_ident() == self._ident:
            raise RuntimeError("the owner thread cannot wait for its own end")
        self._later(self._close_all, last=True)
        self._thread.shutdown(wait=True)
        errors, self._errors = self._errors, []
        if errors:
            raise errors[0]

    def _run(self, function: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> T:
        self._ident = threading.get_ident()
        return function(*args, **kwargs)

    def _open_one(self, key: object, open_: Callable[[], T], close: Callable[[T], object]) -> T:
        thing = open_()
        self._open[key] = (thing, close)
        return thing

    def _later(
        self, function: Callable[..., None], *args: object, last: bool = False
    ) -> Future[None] | None:
        """Queue a clean-up behind the open it belongs to. After the last one there is no need."""
        with self._guard:
            if self._stopped:
                return None
            self._stopped = last
            return self._thread.submit(self._run, function, *args)

    def _close_one(self, key: object) -> None:
        if key in self._open:  # else it was never opened, or stop() was faster
            thing, close = self._open.pop(key)
            close(thing)

    def _close_unwatched(self, key: object) -> None:
        try:
            self._close_one(key)
        except Exception as error:
            self._errors.append(error)

    def _close_all(self) -> None:
        for key in reversed(list(self._open)):  # what was opened last may depend on the others
            self._close_unwatched(key)
