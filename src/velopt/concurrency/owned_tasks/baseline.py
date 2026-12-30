"""The usual way: ``create_task`` and forget."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any, Self, TypeVar

from velopt.concurrency.owned_tasks.optimized import OnError

T = TypeVar("T")


class TaskOwner:
    """Owns nothing: it takes the same arguments, but the event loop is left to deal with it all."""

    def __init__(
        self, *, limit: int = 1000, on_error: OnError | None = None, grace: float = 5.0
    ) -> None:
        self.started = 0

    def start(self, work: Coroutine[Any, Any, T], *, name: str | None = None) -> asyncio.Task[T]:
        self.started += 1
        return asyncio.get_running_loop().create_task(work, name=name)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None
