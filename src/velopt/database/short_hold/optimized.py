"""Borrow a connection for a step, give it back before waiting for anything else.

A pool of ``n`` connections serves far more than ``n`` jobs, as long as nobody sits on one. When
jobs keep theirs while they wait for another service, ``n`` slow answers stop everybody. When
they need a second connection of the same pool, ``n`` jobs can wait for each other for ever, and
a larger pool only moves the number at which that happens.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any, Generic, TypeVar

C = TypeVar("C")
F = TypeVar("F")
A = TypeVar("A")
R = TypeVar("R")


class HoldError(RuntimeError):
    """This task still holds a connection of the pool. The code is wrong; a retry cannot help."""


class StepPool(Generic[C]):
    """Hands out connections per step and refuses the two ways to hold one for too long.

    ``checkout`` opens the pool's own ``async with`` block, for example ``pool.connection`` or
    ``pool.acquire``; size, order and health of the connections stay the pool's business. Use from
    one event loop. Safe under cancellation as far as ``checkout`` is.
    """

    def __init__(self, checkout: Callable[[], AbstractAsyncContextManager[C]]) -> None:
        self._checkout = checkout
        self._holding: set[asyncio.Task[Any]] = set()

    def _task_with_empty_hands(self, wish: str) -> asyncio.Task[Any]:
        task = asyncio.current_task()
        if task is None:
            raise RuntimeError("a connection can only be borrowed inside a task")
        if task in self._holding:
            raise HoldError(f"this task cannot {wish}: it still holds a connection of this pool")
        return task

    @asynccontextmanager
    async def step(self) -> AsyncIterator[C]:
        """One connection for one step.

        Raises :class:`HoldError` at once when this task already has one, or waits for one. The
        nested checkout would work in every test and stop the program under load.
        """
        task = self._task_with_empty_hands("borrow a second connection")
        self._holding.add(task)
        try:
            async with self._checkout() as connection:
                yield connection
        finally:
            self._holding.discard(task)

    async def outside(self, wait: Callable[[], Awaitable[A]]) -> A:
        """Wait for something that is not the database, sure that no connection waits along.

        Raises :class:`HoldError`, without calling ``wait``, when this task holds a connection.
        """
        self._task_with_empty_hands("wait for something else")
        return await wait()


async def read_wait_write(
    steps: StepPool[C],
    read: Callable[[C], Awaitable[F]],
    wait: Callable[[F], Awaitable[A]],
    write: Callable[[C, A], Awaitable[R]],
) -> R:
    """The common job in steps: read, ask somebody else, write. Returns what ``write`` returns.

    ``read`` and ``write`` run in two transactions: what was read may have changed since, so
    ``write`` must check what it relies on (a version number, a state column).
    """
    async with steps.step() as connection:
        found = await read(connection)
    answer = await steps.outside(lambda: wait(found))
    async with steps.step() as connection:
        return await write(connection, answer)
