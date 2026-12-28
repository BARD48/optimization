"""Read one item ahead of an async iterator."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterable, AsyncIterator
from typing import Any, Generic, Self, TypeVar

T = TypeVar("T")

_END: Any = object()


class Prefetcher(Generic[T]):
    """An async iterator over ``source`` that keeps one item ready. Made by :func:`prefetch`."""

    def __init__(self, source: AsyncIterable[T]) -> None:
        self._source: AsyncIterator[T] = aiter(source)
        self._next: asyncio.Task[T] | None = None
        self._open = False
        #: Items whose preparation was begun and that nobody received: 0 or 1.
        self.discarded = 0

    async def _prepare(self) -> T:
        return await anext(self._source, _END)

    async def __aenter__(self) -> Self:
        self._open = True
        self._next = asyncio.create_task(self._prepare())
        return self

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> T:
        """The next item, or the source's error. If the wait is cancelled, no item is lost."""
        if not self._open:
            raise RuntimeError("iterate inside 'async with prefetch(...)'")
        while (task := self._next) is not None:
            await asyncio.wait({task})
            if task is not self._next:
                continue  # another consumer has taken this one
            self._next = None
            item = task.result()
            if item is _END:
                break
            self._next = asyncio.create_task(self._prepare())
            return item
        raise StopAsyncIteration

    async def __aexit__(self, *_: object) -> None:
        """Stop: cancel the preparation, wait for its cleanup and close the source."""
        task, self._next = self._next, None
        held_back = None
        if task is not None:
            task.cancel()
            while not task.done():
                try:
                    await asyncio.wait({task})
                except asyncio.CancelledError as error:
                    held_back = error
            failed = not task.cancelled() and task.exception() is not None
            if not failed and (task.cancelled() or task.result() is not _END):
                self.discarded += 1
        close = getattr(self._source, "aclose", None)
        if close is not None:
            await close()
        if held_back is not None:
            raise held_back


def prefetch(source: AsyncIterable[T]) -> Prefetcher[T]:
    """``async with prefetch(source) as items: async for item in items: ...``

    The first item is prepared on entering the block. From then on exactly one item is prepared
    while the one before is used: the source is never asked twice at a time, and the order stays.

    An error of the source is raised where its item would have come. Leaving the block, by
    ``break``, an error or a cancellation, cancels the preparation and closes the source.
    """
    return Prefetcher(source)
