"""The usual way: every request runs, and each publishes its result when it is done."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, Generic, Self, TypeVar

T = TypeVar("T")


class RunAll(Generic[T]):
    """What is shown at the end is the answer that came last, not the one that was asked last."""

    def __init__(
        self,
        publish: Callable[[T], object],
        *,
        on_error: Callable[[Exception], object] | None = None,
    ) -> None:
        self._publish, self._on_error = publish, on_error
        self._running: set[asyncio.Task[None]] = set()
        self._count = 0

    def submit(self, work: Callable[..., Awaitable[T]], *args: Any) -> int:
        task = asyncio.get_running_loop().create_task(self._run(work, args))
        self._running.add(task)
        task.add_done_callback(self._running.discard)
        self._count += 1
        return self._count

    async def _run(self, work: Callable[..., Awaitable[T]], args: tuple[Any, ...]) -> None:
        try:
            self._publish(await work(*args))
        except Exception as error:
            if self._on_error is not None:
                self._on_error(error)

    async def settled(self) -> None:
        while self._running:
            await asyncio.wait(self._running)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.settled()
