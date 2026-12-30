"""The usual way: a downstream call for every item."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from typing import Generic, Self, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class CallEach(Generic[K, V]):
    """The same method, one item at a time."""

    def __init__(self, call: Callable[[list[K]], Awaitable[Sequence[V | BaseException]]]) -> None:
        self._call = call

    async def get(self, item: K) -> V:
        (result,) = await self._call([item])
        if isinstance(result, BaseException):
            raise result
        return result

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None
