"""A connection pool for each tenant that is active, and none for the others.

With a database per tenant, a pool per tenant opened at the start costs connections for customers
who will not appear today. Here a pool is opened by its first user, shared by everybody who
arrives meanwhile, closed when it was idle for long enough, and replaced when the tenant's address
or password changes. There are never more than ``limit``.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Hashable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from typing import Generic, TypeVar

T = TypeVar("T")
P = TypeVar("P")


class TooManyPools(RuntimeError):
    """The limit is reached and every pool is in use. Try again later, or raise the limit."""


@dataclass(eq=False)
class _Entry(Generic[T, P]):
    target: T
    opening: asyncio.Future[P]
    last_used: float
    users: int = 0
    gone: asyncio.Event = field(default_factory=asyncio.Event)


class TenantPools(Generic[T, P]):
    """Pools by tenant, for one event loop.

    ``open_pool(target)`` opens one, ``close_pool(pool)`` closes one. ``limit`` counts every pool
    that is not closed yet, also those that are being opened, replaced or closed.
    """

    def __init__(
        self,
        open_pool: Callable[[T], Awaitable[P]],
        close_pool: Callable[[P], Awaitable[object]],
        *,
        limit: int,
        idle_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if limit < 1 or idle_seconds < 0:
            raise ValueError("limit must be at least 1 and idle_seconds must not be negative")
        self._open_pool, self._close_pool = open_pool, close_pool
        self._limit, self._idle_seconds, self._clock = limit, idle_seconds, clock
        self._entries: dict[Hashable, _Entry[T, P]] = {}
        self._replaced: set[_Entry[T, P]] = set()  # no new users, but the old ones are not done
        self._closing: set[asyncio.Task[None]] = set()  # places that will be free soon
        self._closed = False

    @property
    def size(self) -> int:
        """Pools that are not closed yet."""
        return len(self._entries) + len(self._replaced) + len(self._closing)

    @asynccontextmanager
    async def use(self, tenant: Hashable, target: T) -> AsyncIterator[P]:
        """The tenant's pool, opened now if need be. It is not closed while the block runs.

        ``target`` says where the tenant is *now*. When it differs from that of the open pool, a
        new pool is opened, and the old one is closed as soon as its last user has left.

        An error of ``open_pool`` reaches everybody who waited for that pool; the next call tries
        again. Raises :class:`TooManyPools` when there is no place and no idle pool to close.
        A caller that is cancelled while the pool opens does not disturb the others.
        """
        if self._closed:
            raise RuntimeError("the pools are closed")
        entry = self._entries.get(tenant)
        if entry is not None and entry.target != target:
            self._retire(tenant)
            entry = None
        if entry is None:
            place = self._find_place()
            opening = asyncio.ensure_future(self._open(target, place))
            entry = self._entries[tenant] = _Entry(target, opening, self._clock())
            opening.add_done_callback(lambda done: self._opened(tenant, done))
        # Counted before the first await: from here on nobody closes it.
        entry.users += 1
        try:
            yield await asyncio.shield(entry.opening)
        finally:
            entry.users -= 1
            entry.last_used = self._clock()
            if entry in self._replaced and not entry.users:
                self._replaced.discard(entry)
                self._shut(entry)

    async def close_idle(self) -> int:
        """Close pools nobody has used for ``idle_seconds``; returns how many. Call it regularly."""
        now = self._clock()
        overdue = [
            tenant
            for tenant, entry in self._entries.items()
            if self._is_idle(entry) and now - entry.last_used >= self._idle_seconds
        ]
        leaving = [self._retire(tenant) for tenant in overdue]
        await asyncio.gather(*(entry.gone.wait() for entry in leaving))
        return len(leaving)

    async def close(self) -> None:
        """Refuse new users, wait for the present ones, and close every pool."""
        self._closed = True
        leaving = [*self._replaced, *(self._retire(tenant) for tenant in list(self._entries))]
        await asyncio.gather(*(entry.gone.wait() for entry in leaving))
        while self._closing:
            await asyncio.wait(self._closing)

    @staticmethod
    def _is_idle(entry: _Entry[T, P]) -> bool:
        return not entry.users and entry.opening.done()

    def _find_place(self) -> asyncio.Task[None] | None:
        """Make room for one more pool. The task returned must end before the pool is opened."""
        if self.size < self._limit:
            return None
        if not self._closing:
            idle = [tenant for tenant, entry in self._entries.items() if self._is_idle(entry)]
            if not idle:
                raise TooManyPools(f"all {self._limit} pools are in use")
            self._retire(min(idle, key=lambda tenant: self._entries[tenant].last_used))
        return self._closing.pop()

    async def _open(self, target: T, place: asyncio.Task[None] | None) -> P:
        if place is not None:
            await asyncio.wait([place])
        return await self._open_pool(target)

    def _opened(self, tenant: Hashable, opening: asyncio.Future[P]) -> None:
        failed = opening.cancelled() or opening.exception() is not None
        entry = self._entries.get(tenant)
        if failed and entry is not None and entry.opening is opening:
            del self._entries[tenant]  # the next user starts again

    def _retire(self, tenant: Hashable) -> _Entry[T, P]:
        """No new users from now on. Closed at once, or by the last user who leaves."""
        entry = self._entries.pop(tenant)
        if entry.users:
            self._replaced.add(entry)
        else:
            self._shut(entry)
        return entry

    def _shut(self, entry: _Entry[T, P]) -> None:
        task = asyncio.ensure_future(self._end(entry))
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)

    async def _end(self, entry: _Entry[T, P]) -> None:
        try:
            with suppress(Exception):  # it never opened, or could not say goodbye: it is gone
                await self._close_pool(await entry.opening)
        finally:
            entry.gone.set()
