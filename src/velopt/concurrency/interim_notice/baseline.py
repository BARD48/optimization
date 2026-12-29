"""The usual way: nothing is said until the output comes."""

from __future__ import annotations

from collections.abc import AsyncGenerator, AsyncIterable
from typing import TypeVar

T = TypeVar("T")


async def silently(source: AsyncIterable[T]) -> AsyncGenerator[T, None]:
    async for item in source:
        yield item
