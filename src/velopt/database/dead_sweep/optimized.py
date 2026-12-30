"""An async connection pool that sweeps out dead connections together.

When the server restarts, every idle connection of the pool dies at the same moment, but the pool
does not know. It hands them out one by one, and each one fails a caller. The first failure is
enough to suspect them all: this pool then checks every idle connection once, at the same time,
while callers wait for the result. As long as nothing fails, no check is ever sent.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Generic, TypeVar

C = TypeVar("C")


@dataclass(eq=False)
class _Member(Generic[C]):
    connection: C
    #: The sweep this connection is known to have survived.
    trusted: int


class SweepingPool(Generic[C]):
    """Up to ``size`` connections, opened on demand, for one event loop.

    ``connect`` opens one, ``close`` closes one. ``is_broken`` says from what the driver already
    knows, without a statement, whether a connection failed while it was used. ``check`` sends a
    cheap statement; an exception, or no answer within ``check_seconds``, means dead.

    Callers are served in the order they came. A cancelled one gives back what it had.
    """

    def __init__(
        self,
        connect: Callable[[], Awaitable[C]],
        is_broken: Callable[[C], bool],
        close: Callable[[C], Awaitable[object]],
        *,
        check: Callable[[C], Awaitable[object]],
        size: int,
        check_seconds: float = 2.0,
    ) -> None:
        if size < 1 or check_seconds <= 0:
            raise ValueError("size must be at least 1 and check_seconds positive")
        self._connect, self._is_broken, self._close = connect, is_broken, close
        self._check, self._check_seconds = check, check_seconds
        self._size = size
        self._slots = asyncio.Semaphore(size)
        self._idle: list[_Member[C]] = []
        self._suspects: list[_Member[C]] = []
        self._dead: list[_Member[C]] = []
        self._sweeper: asyncio.Task[None] | None = None
        self._sweeps = 0
        self._closed = False

    @property
    def sweeps(self) -> int:
        """How often a dead connection made the pool look at the others."""
        return self._sweeps

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[C]:
        """Borrow a connection. An error of the block is passed on; it is not retried here."""
        if self._closed:
            raise RuntimeError("the pool is closed")
        async with self._slots:
            if self._closed:
                raise RuntimeError("the pool is closed")
            while not self._idle and self._sweeper is not None:
                # Live ones may come back; opening more now could exceed the size.
                await asyncio.wait([self._sweeper])
            if self._idle:
                member = self._idle.pop()
            else:
                sweeps = self._sweeps
                member = _Member(await self._connect(), sweeps)
            try:
                yield member.connection
            finally:
                self._take_back(member)

    async def close(self) -> None:
        """Refuse new callers, wait until every connection is back, and close them all."""
        self._closed = True
        taken = 0
        try:
            while taken < self._size:
                await self._slots.acquire()
                taken += 1
            self._dead += self._idle
            self._idle.clear()
            self._start_sweeper()
            while self._sweeper is not None:
                await asyncio.wait([self._sweeper])
        finally:
            for _ in range(taken):  # a second call must not wait for ever
                self._slots.release()

    def _take_back(self, member: _Member[C]) -> None:
        if self._is_broken(member.connection):
            self._dead.append(member)
            if member.trusted == self._sweeps:
                # The first sign of trouble since the last sweep: trust nobody any more.
                self._sweeps += 1
                self._suspects += self._idle
                self._idle.clear()
        elif member.trusted < self._sweeps:
            self._suspects.append(member)  # it was in use during a sweep
        else:
            self._idle.append(member)
            return
        self._start_sweeper()

    def _start_sweeper(self) -> None:
        if self._sweeper is None:
            self._sweeper = asyncio.create_task(self._sweep())

    async def _sweep(self) -> None:
        """Check all suspects at once and close the dead; there is never a second one running."""
        try:
            while self._suspects or self._dead:
                dead, self._dead = self._dead, []
                suspects, self._suspects = self._suspects, []
                sweep = self._sweeps
                answers = await asyncio.gather(
                    *(self._in_time(self._check(m.connection)) for m in suspects)
                )
                for member, alive in zip(suspects, answers, strict=True):
                    member.trusted = sweep
                    if not alive:
                        dead.append(member)
                    elif sweep == self._sweeps:
                        self._idle.append(member)
                    else:
                        self._suspects.append(member)
                await asyncio.gather(*(self._in_time(self._close(m.connection)) for m in dead))
        finally:
            self._sweeper = None

    async def _in_time(self, work: Awaitable[object]) -> bool:
        """Whether ``work`` succeeded in time. A server that is away must not hold up the pool."""
        try:
            async with asyncio.timeout(self._check_seconds):
                await work
        except Exception:
            return False
        return True
