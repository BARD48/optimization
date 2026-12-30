"""The usual way: pass the items on, and be silent while there are none."""

from __future__ import annotations

from collections.abc import AsyncGenerator, AsyncIterable
from typing import TypeVar

T = TypeVar("T")


async def without_heartbeat(source: AsyncIterable[T]) -> AsyncGenerator[T, None]:
    async for item in source:
        yield item
