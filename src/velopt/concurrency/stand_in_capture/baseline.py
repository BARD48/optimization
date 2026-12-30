"""The usual way: input waits until the processor has loaded."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Generic, TypeVar

from velopt.concurrency.stand_in_capture.optimized import Processed

U = TypeVar("U")
R = TypeVar("R")


class LoadThenProcess(Generic[U, R]):
    """The same ``put`` and ``async with``; units are processed in order once loading is done."""

    def __init__(self, load: Callable[[], Awaitable[Callable[[U], Awaitable[R]]]]) -> None:
        self._load = load
        self._loader: asyncio.Task[Callable[[U], Awaitable[R]]] | None = None
        self._turn = asyncio.Lock()
        self._tasks: list[asyncio.Task[Processed[R]]] = []

    def put(self, unit: U) -> asyncio.Future[Processed[R]]:
        task = asyncio.get_running_loop().create_task(self._process(unit))
        self._tasks.append(task)
        return task

    async def _process(self, unit: U) -> Processed[R]:
        assert self._loader is not None
        async with self._turn:  # a lock wakes its waiters in the order in which they came
            handler = await self._loader
            return Processed(await handler(unit), True)

    async def __aenter__(self) -> LoadThenProcess[U, R]:
        self._loader = asyncio.ensure_future(self._load())
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._tasks:
            await asyncio.wait(self._tasks)
