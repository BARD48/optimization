"""Hold the advisory locks of many jobs on one PostgreSQL session.

An advisory lock belongs to the session that took it. A job that locks on a pooled connection
keeps that connection for as long as it runs, so ten long jobs need ten connections that do
nothing. One session can hold any number of locks, which leaves two things to take care of: a
session is never refused a lock it has, so jobs of the same process must queue here first; and
when the one session ends, all its locks are gone at once.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from typing import Any, TypeVar

import psycopg

T = TypeVar("T")

_TRY = "SELECT pg_try_advisory_lock(%s::bigint)"
_UNLOCK = "SELECT pg_advisory_unlock(%s::bigint)"
_ALIVE = "SELECT %s::bigint IS NOT NULL"


class SessionLost(RuntimeError):
    """The session that held the locks is gone, or could not be opened: nothing is locked."""


@dataclass(eq=False)
class HeldLock:
    """A lock that was granted. ``session_pid`` is the server process that holds it."""

    key: int
    session_pid: int
    #: The session ended while this lock was held. Another process may have it by now.
    lost: bool = False


class LockSession:
    """Advisory locks for all jobs of one event loop, on one connection of their own.

    ``connect`` opens that connection; it must be a direct one, not one behind a pooler that
    shares sessions. It is opened on first use, and again on the first use after a loss. The keys
    are those of ``pg_advisory_lock(bigint)``, so programs that lock the usual way are excluded.

    ``answer_seconds`` limits each statement. When one fails or takes longer, nobody knows what
    the server did, so the connection is closed: a session that has ended holds nothing.
    """

    def __init__(
        self,
        connect: Callable[[], Awaitable[psycopg.AsyncConnection[Any]]],
        *,
        first_pause: float = 0.02,
        longest_pause: float = 1.0,
        answer_seconds: float = 10.0,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        if not 0 < first_pause <= longest_pause:
            raise ValueError("pauses must be positive, the first not above the longest")
        if answer_seconds <= 0:
            raise ValueError("answer_seconds must be positive")
        self._connect = connect
        self._first_pause, self._longest_pause = first_pause, longest_pause
        self._answer_seconds = answer_seconds
        self._sleep = sleep
        self._connection: psycopg.AsyncConnection[Any] | None = None
        self._line = asyncio.Lock()  # one statement at a time
        self._held: dict[int, HeldLock] = {}
        self._turns: dict[int, tuple[asyncio.Lock, int]] = {}

    async def __aenter__(self) -> LockSession:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    @asynccontextmanager
    async def hold(self, key: int) -> AsyncIterator[HeldLock]:
        """Wait for the lock ``key``, hold it for the block, give it back.

        Jobs of this process get it in the order they came; between processes it is polled, with
        pauses that double up to ``longest_pause``. To wait for a limited time only, put
        ``asyncio.timeout`` around it: a cancelled wait leaves nothing locked. Not re-entrant.

        Raises :class:`SessionLost` when the session cannot be used, and at the end of the block
        when it was lost meanwhile and the block itself did not fail.
        """
        if not -(2**63) <= key < 2**63:
            raise ValueError("an advisory lock's key is a signed 64 bit number")
        async with self._turn(key):
            try:
                lock = await self._acquire(key)
                yield lock
            finally:
                await self._to_the_end(self._release(key))
            if lock.lost:
                raise SessionLost(f"lock {key} was lost before its job ended")

    async def check(self) -> None:
        """Ask the server whether the session lives. Raises :class:`SessionLost` when it does not.

        The loss of an idle session shows only when it is used, so call this now and then, for
        instance before each step of a long job. Every lock's ``lost`` is up to date afterwards.
        """
        await self._to_the_end(self._check())

    async def close(self) -> None:
        """End the session. Locks that are still held are lost."""
        await self._to_the_end(self._close())

    @asynccontextmanager
    async def _turn(self, key: int) -> AsyncIterator[None]:
        """The queue inside this process: the server would grant its own session every time."""
        turn, users = self._turns.get(key, (asyncio.Lock(), 0))
        self._turns[key] = (turn, users + 1)
        try:
            async with turn:
                yield
        finally:
            users = self._turns[key][1]
            if users == 1:
                del self._turns[key]
            else:
                self._turns[key] = (turn, users - 1)

    async def _acquire(self, key: int) -> HeldLock:
        pause = self._first_pause
        while True:
            lock = await self._to_the_end(self._try(key))
            if lock is not None:
                return lock
            await self._sleep(pause)
            pause = min(pause * 2, self._longest_pause)

    async def _to_the_end(self, work: Coroutine[Any, Any, T]) -> T:
        """Let ``work`` finish even when the caller is cancelled, and only then pass that on.

        A statement cut short may have been carried out. Waiting for its answer, which takes
        ``answer_seconds`` at most, is what makes it possible to give back what it granted.
        """
        task = asyncio.ensure_future(work)
        cancelled: asyncio.CancelledError | None = None
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError as error:
                cancelled = error
            except Exception:
                break  # the task's own error, raised below
        if cancelled is not None:
            if not task.cancelled():
                task.exception()  # seen, but the caller is leaving
            raise cancelled
        return task.result()

    async def _try(self, key: int) -> HeldLock | None:
        async with self._line:
            if not await self._ask(_TRY, key):
                return None
            assert self._connection is not None
            lock = self._held[key] = HeldLock(key, self._connection.info.backend_pid)
            return lock

    async def _release(self, key: int) -> None:
        async with self._line:
            if key not in self._held:
                return  # never granted, or gone with its session
            with suppress(SessionLost):  # the lock is marked, and hold() reports it
                if await self._ask(_UNLOCK, key):
                    del self._held[key]
                else:
                    await self._lose()  # the server says it was not ours: trust nothing

    async def _check(self) -> None:
        async with self._line:
            if self._connection is not None:
                await self._ask(_ALIVE, 0)

    async def _close(self) -> None:
        async with self._line:
            await self._lose()

    async def _ask(self, query: str, key: int) -> bool:
        """One statement and its answer; after any trouble the session is closed."""
        try:
            async with asyncio.timeout(self._answer_seconds):
                if self._connection is None:
                    self._connection = await self._connect()
                    # Without it the session would sit in an open transaction between two locks.
                    await self._connection.set_autocommit(True)
                cursor = await self._connection.execute(query, (key,))
                row = await cursor.fetchone()
        except Exception as error:
            await self._lose()
            raise SessionLost(
                f"the lock session failed: {error or type(error).__name__}"
            ) from error
        except BaseException:
            await self._lose()
            raise
        return bool(row and row[0])

    async def _lose(self) -> None:
        for lock in self._held.values():
            lock.lost = True
        self._held.clear()
        connection, self._connection = self._connection, None
        if connection is not None:
            await connection.close()
