"""The usual way: open a pool for every known tenant when the program starts."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Hashable, Mapping
from contextlib import asynccontextmanager
from typing import Generic, TypeVar

T = TypeVar("T")
P = TypeVar("P")


class EagerPools(Generic[T, P]):
    """All pools are open from ``open`` to ``close``, whether anybody uses them or not."""

    def __init__(
        self,
        open_pool: Callable[[T], Awaitable[P]],
        close_pool: Callable[[P], Awaitable[object]],
    ) -> None:
        self._open_pool, self._close_pool = open_pool, close_pool
        self._pools: dict[Hashable, P] = {}

    async def open(self, targets: Mapping[Hashable, T]) -> None:
        pools = await asyncio.gather(*(self._open_pool(target) for target in targets.values()))
        self._pools = dict(zip(targets, pools, strict=True))

    @asynccontextmanager
    async def use(self, tenant: Hashable, target: T) -> AsyncIterator[P]:
        """``target`` is ignored: a tenant that moved needs a restart of the program."""
        yield self._pools[tenant]

    async def close(self) -> None:
        await asyncio.gather(*(self._close_pool(pool) for pool in self._pools.values()))
        self._pools.clear()
