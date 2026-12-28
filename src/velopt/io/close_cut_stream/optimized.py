"""Close an async stream at the moment its consumer leaves, not when the garbage collector comes.

``break`` ends a loop, but not the async generator behind it. That one stays suspended, with its
connection, its lock and the work it started, until nobody refers to it any more and the event loop
finds the time. Closing it is one ``await`` that is easily forgotten, also on errors and
cancellation; here it is the end of a ``with`` block.
"""

from __future__ import annotations

from collections.abc import AsyncIterable, AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, TypeVar

T = TypeVar("T")


@asynccontextmanager
async def closing_stream(
    stream: AsyncIterable[T], *upstream: AsyncIterable[Any]
) -> AsyncIterator[AsyncIterable[T]]:
    """Give out ``stream`` for one ``async for`` and close it when the block ends, however it ends.

    An async generator does not close the one it reads from. Name such sources in ``upstream``,
    nearest first; they are closed after ``stream`` in that order. All of them are closed, even
    if one fails or the task is cancelled meanwhile; the first error is raised at the end. Things
    without an ``aclose`` method are left alone.
    """
    try:
        yield stream
    finally:
        await _close_all((stream, *upstream))


async def _close_all(streams: tuple[AsyncIterable[Any], ...]) -> None:
    first: BaseException | None = None
    for stream in streams:
        close = getattr(stream, "aclose", None)
        if close is None:
            continue
        try:
            await close()
        except BaseException as error:  # also a cancellation: the others must still be closed
            first = first or error
    if first is not None:
        raise first
