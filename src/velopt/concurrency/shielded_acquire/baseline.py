"""The usual way: await the acquire, then ``try`` and ``finally``."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import TypeVar

T = TypeVar("T")


@asynccontextmanager
async def acquire_safely(
    acquire: Callable[[], Awaitable[T]], release: Callable[[T], Awaitable[object]]
) -> AsyncIterator[T]:
    """Correct as long as nobody cancels during ``acquire`` or ``release``."""
    resource = await acquire()
    try:
        yield resource
    finally:
        await release(resource)
