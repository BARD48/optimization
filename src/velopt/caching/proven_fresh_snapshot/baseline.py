"""The usual way: read on each request, because the value might have changed."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Generic, TypeVar

T = TypeVar("T")


class ReadEachTime(Generic[T]):
    """Always current, and one round trip for each request."""

    def __init__(self, read: Callable[[], Awaitable[tuple[int, T]]]) -> None:
        self._read = read

    async def get(self) -> T:
        return (await self._read())[1]
