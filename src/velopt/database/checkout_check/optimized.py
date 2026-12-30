"""An async connection pool that checks a connection when it was idle for a while.

A connection that was used a moment ago is almost certainly alive. One that lay in the pool for
minutes may have been cut by a firewall, a time limit or a restart, and nobody noticed. So the
pool sends a cheap statement only to the second kind, replaces what does not answer, and callers
never meet it.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Generic, TypeVar

C = TypeVar("C")


class CheckedPool(Generic[C]):
    """Up to ``size`` connections, opened on demand, for one event loop.

    ``connect`` opens one, ``close`` closes one, ``is_broken`` says without a statement whether
    one failed while it was used. ``check`` sends a cheap statement; an exception, or no answer
    within ``check_seconds``, means dead.

    A connection that was idle for longer than ``trust_seconds`` is checked before it is handed
    out. After ``attempts`` dead ones in a row the pool opens a new one instead of checking the
    rest, so a checkout has a known worst case. An error from ``connect`` reaches the caller.
    """

    def __init__(
        self,
        connect: Callable[[], Awaitable[C]],
        is_broken: Callable[[C], bool],
        close: Callable[[C], Awaitable[object]],
        *,
        check: Callable[[C], Awaitable[object]],
        size: int,
        trust_seconds: float = 30.0,
        attempts: int = 3,
        check_seconds: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if size < 1 or attempts < 1:
            raise ValueError("size and attempts must be at least 1")
        if trust_seconds < 0 or check_seconds <= 0:
            raise ValueError("trust_seconds must not be negative, check_seconds must be positive")
        self._connect, self._is_broken, self._close = connect, is_broken, close
        self._check, self._check_seconds = check, check_seconds
        self._size, self._attempts = size, attempts
        self._trust_seconds, self._clock = trust_seconds, clock
        self._slots = asyncio.Semaphore(size)
        self._idle: list[tuple[C, float]] = []  # the last one used is at the end
        self._closing: set[asyncio.Task[bool]] = set()
        self._closed = False

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[C]:
        """Borrow a connection that was used a moment ago or has just answered."""
        async with self._slots:
            if self._closed:
                raise RuntimeError("the pool is closed")
            connection = await self._take()
            try:
                yield connection
            finally:
                if self._is_broken(connection):
                    self._discard(connection)
                else:
                    self._idle.append((connection, self._clock()))

    async def close(self) -> None:
        """Refuse new callers, wait until every connection is back, and close them all."""
        self._closed = True
        taken = 0
        try:
            while taken < self._size:
                await self._slots.acquire()
                taken += 1
            while self._idle:
                self._discard(self._idle.pop()[0])
            while self._closing:
                await asyncio.wait(self._closing)
        finally:
            for _ in range(taken):  # a second call must not wait for ever
                self._slots.release()

    async def _take(self) -> C:
        for _ in range(self._attempts):
            if not self._idle:
                break
            connection, since = self._idle.pop()
            if self._clock() - since <= self._trust_seconds:
                return connection
            alive = False
            try:
                alive = await self._in_time(self._check(connection))
            finally:
                if not alive:  # also when the caller was cancelled: its state is unknown
                    self._discard(connection)
            if alive:
                return connection
        return await self._connect()

    def _discard(self, connection: C) -> None:
        """Close it in the background: the caller need not wait, nor can a cancel leave it open."""
        task = asyncio.ensure_future(self._in_time(self._close(connection)))
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)

    async def _in_time(self, work: Awaitable[object]) -> bool:
        """Whether ``work`` succeeded in time. A dead peer must not hold up the caller."""
        try:
            async with asyncio.timeout(self._check_seconds):
                await work
        except Exception:
            return False
        return True
