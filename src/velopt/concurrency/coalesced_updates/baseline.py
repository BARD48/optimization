"""The usual way: every update is delivered."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Generic, Self, TypeVar

T = TypeVar("T")


class DeliverAll(Generic[T]):
    """One delivery for each update, in order."""

    def __init__(
        self,
        deliver: Callable[[T], Awaitable[object]],
        *,
        on_error: Callable[[Exception], object] | None = None,
    ) -> None:
        self._deliver, self._on_error = deliver, on_error
        self._pending: deque[T] = deque()
        self._worker: asyncio.Task[None] | None = None

    def update(self, state: T) -> None:
        self._pending.append(state)
        if self._worker is None or self._worker.done():
            self._worker = asyncio.get_running_loop().create_task(self._work())

    async def _work(self) -> None:
        while self._pending:
            try:
                await self._deliver(self._pending.popleft())
            except Exception as error:
                if self._on_error is not None:
                    self._on_error(error)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._worker is not None:
            await self._worker
