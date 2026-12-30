"""A job that keeps one connection from its first step to its last, with its lock on it.

A lock of the database session and the writes it protects are then in the same session. When that
session is lost, the lock is gone, and so is the only way to write: nobody can go on without the
lock by accident.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Hashable, Iterable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

C = TypeVar("C")


@dataclass(frozen=True)
class Step(Generic[C]):
    """``prepare`` works without the database, then ``write`` gets a connection and its result."""

    write: Callable[[C, Any], Awaitable[Any]]
    prepare: Callable[[], Awaitable[Any]] | None = None


async def run_held_job(
    checkout: Callable[[], AbstractAsyncContextManager[C]],
    locked: Callable[[C, Hashable], AbstractAsyncContextManager[object]],
    key: Hashable,
    steps: Iterable[Step[C]],
) -> list[Any]:
    """Run ``steps`` in order while ``key`` is locked, all on one connection.

    ``checkout()`` lends a connection, ``locked(connection, key)`` holds the lock in its session.
    Returns what the steps have written. The first error ends the job; the steps before it stay
    done. The lock is released before the connection is given back.
    """
    async with checkout() as connection, locked(connection, key):
        results = []
        for step in steps:
            value = await step.prepare() if step.prepare else None
            results.append(await step.write(connection, value))
        return results
