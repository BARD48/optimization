"""The usual way: every event starts the job."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Hashable
from typing import Any, Generic, Self, TypeVar

K = TypeVar("K", bound=Hashable)


class JobPerEvent(Generic[K]):
    """Runs of the same key are kept in order by a lock, but none is saved."""

    def __init__(self, job: Callable[[K], Awaitable[object]]) -> None:
        self._job = job
        self._locks: dict[K, asyncio.Lock] = {}
        self._runs: set[asyncio.Task[Any]] = set()

    def event(self, key: K) -> None:
        run = asyncio.get_running_loop().create_task(self._run(key))
        self._runs.add(run)
        run.add_done_callback(self._runs.discard)

    async def _run(self, key: K) -> None:
        async with self._locks.setdefault(key, asyncio.Lock()):
            await self._job(key)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        while self._runs:
            await asyncio.wait(set(self._runs))
