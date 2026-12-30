"""The usual way: loop over the stream and leave the loop when enough was read."""

from __future__ import annotations

from collections.abc import AsyncIterable
from typing import TypeVar

T = TypeVar("T")


async def take(stream: AsyncIterable[T], count: int) -> list[T]:
    """The first ``count`` items. The stream itself stays open."""
    taken: list[T] = []
    if count < 1:
        return taken
    async for item in stream:
        taken.append(item)
        if len(taken) == count:
            break
    return taken
