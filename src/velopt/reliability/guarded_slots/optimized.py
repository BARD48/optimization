"""A lease: things to give back, tied to the whole life of the work that uses them.

A release written at the end of a function is skipped by an error, a cancellation, and by a
streamed response whose client goes away. A lease runs its releases exactly once, whichever of these
comes first, and can be handed over to a stream that outlives the function.
"""

from __future__ import annotations

from collections import deque
from collections.abc import AsyncIterable, AsyncIterator, Callable, Iterable, Iterator
from types import TracebackType
from typing import Generic, TypeVar

T = TypeVar("T")


class NotAcquired(Exception):
    """The resource said no, so there is nothing to give back."""


class Lease:
    """Holds release functions and calls each of them once, the last one first.

    Use it with ``with``, or call :meth:`close`; both may happen, in any order and from any thread.
    Releases are plain functions, so a cancelled task cannot be interrupted in the middle of them.
    Keep them short: in a coroutine they run on the event loop.
    """

    def __init__(self, *releases: Callable[[], object]) -> None:
        self._releases = deque(releases)
        self._closed = False
        self._handed_over = False

    @property
    def closed(self) -> bool:
        return self._closed

    def add(self, release: Callable[[], object]) -> None:
        """Give this back too. If the lease is over already, that happens at once."""
        self._releases.append(release)
        if self._closed:
            self.close()

    def close(self) -> None:
        """Give everything back. A second call does nothing.

        Every release is called, even if an earlier one fails. One error is then raised as it is,
        several together as an ``ExceptionGroup``.
        """
        self._closed = True
        errors: list[Exception] = []
        while True:
            try:
                # One atomic step, so two threads that close together never get the same one.
                release = self._releases.pop()
            except IndexError:
                break
            try:
                release()
            except Exception as error:
                errors.append(error)
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise ExceptionGroup("several releases failed", errors)

    def stream(self, items: Iterable[T]) -> LeasedStream[T]:
        """Hand the lease over to an iterator that closes it when the last item is out.

        Leaving the ``with`` block normally then no longer closes the lease; the stream does.
        """
        self._must_be_open()
        stream = LeasedStream(iter(items), self)
        self._handed_over = True
        return stream

    def astream(self, items: AsyncIterable[T]) -> AsyncLeasedStream[T]:
        """The same as :meth:`stream` for ``async for``."""
        self._must_be_open()
        stream = AsyncLeasedStream(aiter(items), self)
        self._handed_over = True
        return stream

    def _must_be_open(self) -> None:
        if self._closed:
            raise RuntimeError("the lease is over")

    def __enter__(self) -> Lease:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        if error is None:
            if not self._handed_over:
                self.close()
            return
        try:
            self.close()
        except Exception as second:  # the first error is the one worth reading
            error.add_note(f"giving a resource back failed too: {second!r}")


def leased(acquire: Callable[[], object], release: Callable[[], object]) -> Lease:
    """Acquire now and return the lease that will release.

    Raises :class:`NotAcquired` when ``acquire`` returns ``False``, as a semaphore does that has
    no slot left. What ``acquire`` itself raises is passed on. In both cases nothing is released.
    """
    if acquire() is False:
        raise NotAcquired("no slot is free")
    return Lease(release)


class LeasedStream(Iterator[T], Generic[T]):
    """An iterator that ends its lease at its end, on an error, on ``close`` or when it is dropped.

    A generator with ``finally`` is not enough: if nobody asks for the first item, its body never
    starts, and neither does its ``finally``.
    """

    def __init__(self, items: Iterator[T], lease: Lease) -> None:
        self._items = items
        self._lease = lease
        self._over = False

    def __next__(self) -> T:
        if self._over:
            raise StopIteration
        try:
            return next(self._items)
        except BaseException:  # the end of the items arrives here too, as StopIteration
            self.close()
            raise

    def close(self) -> None:
        """Stop early: close the source, then give everything back. Harmless when repeated."""
        self._over = True
        try:
            close = getattr(self._items, "close", None)
            if close is not None:
                close()
        finally:
            self._lease.close()

    def __del__(self) -> None:
        self.close()


class AsyncLeasedStream(AsyncIterator[T], Generic[T]):
    """:class:`LeasedStream` for ``async for``; a cancellation ends the lease as well."""

    def __init__(self, items: AsyncIterator[T], lease: Lease) -> None:
        self._items = items
        self._lease = lease
        self._over = False

    async def __anext__(self) -> T:
        if self._over:
            raise StopAsyncIteration
        try:
            return await anext(self._items)
        except BaseException:
            await self.aclose()
            raise

    async def aclose(self) -> None:
        """Stop early: close the source, then give everything back. Harmless when repeated."""
        self._over = True
        try:
            aclose = getattr(self._items, "aclose", None)
            if aclose is not None:
                await aclose()
        finally:
            self._lease.close()

    def __del__(self) -> None:
        self._lease.close()  # the source is closed by the event loop's own hook
