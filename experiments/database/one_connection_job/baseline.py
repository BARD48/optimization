"""A job that borrows a connection for each write; its lock is held somewhere else."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable
from contextlib import AbstractAsyncContextManager
from typing import Any, TypeVar

from experiments.database.one_connection_job.optimized import Step

C = TypeVar("C")


async def run_job(
    checkout: Callable[[], AbstractAsyncContextManager[C]],
    locked: Callable[[Hashable], AbstractAsyncContextManager[object]],
    key: Hashable,
    steps: Iterable[Step[C]],
) -> list[Any]:
    """``locked(key)`` holds the lock, for example in one session that all jobs share."""
    async with locked(key):
        results = []
        for step in steps:
            value = await step.prepare() if step.prepare else None
            async with checkout() as connection:
                results.append(await step.write(connection, value))
        return results
