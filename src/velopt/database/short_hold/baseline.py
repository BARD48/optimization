"""The usual way: one connection from the start of the job to its end."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from typing import TypeVar

C = TypeVar("C")
F = TypeVar("F")
A = TypeVar("A")
R = TypeVar("R")


async def read_wait_write(
    checkout: Callable[[], AbstractAsyncContextManager[C]],
    read: Callable[[C], Awaitable[F]],
    wait: Callable[[F], Awaitable[A]],
    write: Callable[[C, A], Awaitable[R]],
) -> R:
    """The connection is held during ``wait``, although nothing uses it then."""
    async with checkout() as connection:
        found = await read(connection)
        answer = await wait(found)
        return await write(connection, answer)
