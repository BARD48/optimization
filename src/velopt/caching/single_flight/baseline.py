"""The usual way: every caller that finds no cached value computes it."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Hashable
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class EachForItself(Generic[K, V]):
    """The interface of ``SingleFlight``; nothing is shared."""

    async def do(self, key: K, compute: Callable[[], Awaitable[V]]) -> V:
        return await compute()


class EachThreadForItself(Generic[K, V]):
    """The interface of ``ThreadSingleFlight``; nothing is shared."""

    def do(self, key: K, compute: Callable[[], V], *, timeout: float | None = None) -> V:
        return compute()
