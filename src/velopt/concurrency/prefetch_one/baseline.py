"""The usual way: the next item is made when it is asked for."""

from __future__ import annotations

from collections.abc import AsyncIterable, AsyncIterator
from contextlib import asynccontextmanager
from typing import TypeVar

T = TypeVar("T")


@asynccontextmanager
async def one_by_one(source: AsyncIterable[T]) -> AsyncIterator[AsyncIterator[T]]:
    """Plain iteration, which closes the source at the end."""
    items = aiter(source)
    try:
        yield items
    finally:
        close = getattr(items, "aclose", None)
        if close is not None:
            await close()


@asynccontextmanager
async def all_ahead(source: AsyncIterable[T]) -> AsyncIterator[AsyncIterator[T]]:
    """The other usual way: make everything first, then use it."""
    items = [item async for item in source]

    async def replay() -> AsyncIterator[T]:
        for item in items:
            yield item

    again = replay()
    try:
        yield again
    finally:
        await again.aclose()  # type: ignore[attr-defined]
