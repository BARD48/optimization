"""Streams from the first source that works, and from that one only.

Until the first item has been handed out, nobody has seen anything and another source may take over.
After it, a change would glue the end of one answer to the beginning of another. So from then on an
error ends the stream, and the stream says that it is incomplete.
"""

from __future__ import annotations

import contextlib
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Callable,
    Generator,
    Iterable,
    Iterator,
    Sequence,
)
from typing import Any, Generic, TypeVar

T = TypeVar("T")

#: Errors that say "this source cannot be used now", as opposed to "the request is wrong".
UNAVAILABLE: tuple[type[Exception], ...] = (ConnectionError, TimeoutError)

_END: Any = object()


class NoSource(ConnectionError):
    """No source gave a first item or an empty answer. ``errors`` holds one error for each."""

    def __init__(self, errors: Sequence[Exception]) -> None:
        super().__init__(f"none of {len(errors)} sources is available")
        self.errors = tuple(errors)


class _Outcome:
    """How a stream went. Final once the iteration has ended."""

    def __init__(self) -> None:
        #: Index of the source the items come from; ``None`` before the first item.
        self.source: int | None = None
        #: ``True`` only when the source came to its regular end.
        self.complete = False
        #: The error that cut the stream short, if there was one.
        self.error: Exception | None = None
        #: Errors of the sources that were passed over.
        self.passed_over: list[Exception] = []

    def raise_if_incomplete(self) -> None:
        """For consumers that have use only for whole answers. Call it after the iteration."""
        if self.error is not None:
            raise self.error
        if not self.complete:
            raise RuntimeError("the stream was not read to its end")


class FallbackStream(_Outcome, Generic[T]):
    """An iterator over one source's items. Use it as a context manager, or call ``close``."""

    def __init__(
        self, sources: Sequence[Callable[[], Iterable[T]]], unavailable: tuple[type[Exception], ...]
    ) -> None:
        super().__init__()
        self._items = self._run(tuple(sources), unavailable)

    def __iter__(self) -> Iterator[T]:
        return self

    def __next__(self) -> T:
        return next(self._items)

    def __enter__(self) -> FallbackStream[T]:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        """Stop reading and close the source. Safe to call more than once."""
        self._items.close()

    def _run(
        self,
        sources: tuple[Callable[[], Iterable[T]], ...],
        unavailable: tuple[type[Exception], ...],
    ) -> Generator[T, None, None]:
        for index, open_source in enumerate(sources):
            opened: Iterable[T] | None = None
            try:
                try:
                    opened = open_source()
                    items = iter(opened)
                    item = next(items, _END)
                except unavailable as error:
                    self.passed_over.append(error)
                    continue
                self.source = index
                try:
                    while item is not _END:
                        yield item
                        item = next(items, _END)
                    self.complete = True
                except Exception as error:
                    self.error = error
                return
            finally:
                close = getattr(opened, "close", None)
                if close is not None:
                    with contextlib.suppress(Exception):  # says nothing about the items
                        close()
        raise NoSource(self.passed_over)


class AsyncFallbackStream(_Outcome, Generic[T]):
    """The same for async sources. Use ``async with``, or call ``aclose``."""

    def __init__(
        self,
        sources: Sequence[Callable[[], AsyncIterable[T]]],
        unavailable: tuple[type[Exception], ...],
    ) -> None:
        super().__init__()
        self._items = self._run(tuple(sources), unavailable)

    def __aiter__(self) -> AsyncIterator[T]:
        return self

    async def __anext__(self) -> T:
        return await anext(self._items)

    async def __aenter__(self) -> AsyncFallbackStream[T]:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Stop reading and close the source. Safe to call more than once."""
        await self._items.aclose()

    async def _run(
        self,
        sources: tuple[Callable[[], AsyncIterable[T]], ...],
        unavailable: tuple[type[Exception], ...],
    ) -> AsyncGenerator[T, None]:
        for index, open_source in enumerate(sources):
            opened: AsyncIterable[T] | None = None
            try:
                try:
                    opened = open_source()
                    items = aiter(opened)
                    item = await anext(items, _END)
                except unavailable as error:
                    self.passed_over.append(error)
                    continue
                self.source = index
                try:
                    while item is not _END:
                        yield item
                        item = await anext(items, _END)
                    self.complete = True
                except Exception as error:
                    self.error = error
                return
            finally:
                close = getattr(opened, "aclose", None)
                if close is not None:
                    with contextlib.suppress(Exception):
                        await close()
        raise NoSource(self.passed_over)


def stream_with_fallback(
    sources: Sequence[Callable[[], Iterable[T]]],
    *,
    unavailable: tuple[type[Exception], ...] = UNAVAILABLE,
) -> FallbackStream[T]:
    """Items of the first source that gives one, or that ends properly without any.

    ``sources`` are functions that open a source; each is called at most once, and only when the
    ones before it failed. A source that fails with one of ``unavailable`` before its first item is
    closed and the next one is tried. Any other error before the first item reaches the caller: a
    wrong request is wrong everywhere. An error after the first item ends the iteration, with
    ``complete`` false and ``error`` set. :class:`NoSource` is raised when no source is left.

    Nothing is opened before the first item is asked for. One consumer at a time.
    """
    return FallbackStream(_some(sources), unavailable)


def stream_with_fallback_async(
    sources: Sequence[Callable[[], AsyncIterable[T]]],
    *,
    unavailable: tuple[type[Exception], ...] = UNAVAILABLE,
) -> AsyncFallbackStream[T]:
    """Like :func:`stream_with_fallback` for functions that return async iterables.

    Cancellation is never taken for a failed source: it closes the source and goes on to the caller.
    """
    return AsyncFallbackStream(_some(sources), unavailable)


def _some(sources: Sequence[Any]) -> Sequence[Any]:
    if not sources:
        raise ValueError("at least one source")
    return sources
