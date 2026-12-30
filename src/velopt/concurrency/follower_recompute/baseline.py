"""The usual way: the first caller starts a task, and everybody awaits that task."""

from __future__ import annotations

import asyncio
import functools
from collections.abc import Awaitable, Callable, Hashable
from typing import Any, TypeVar

V = TypeVar("V")


def shared_await(compute: Callable[..., Awaitable[V]]) -> Callable[..., Awaitable[V]]:
    """Whoever is cancelled while awaiting the task cancels it, and with it all the others."""
    active: dict[tuple[Hashable, ...], asyncio.Task[V]] = {}

    async def _compute(*args: Any) -> V:
        try:
            return await compute(*args)
        finally:
            del active[args]

    @functools.wraps(compute)
    async def shared(*args: Any) -> V:
        if args not in active:
            active[args] = asyncio.get_running_loop().create_task(_compute(*args))
        return await active[args]

    return shared
