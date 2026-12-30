"""The usual way: wait for everything, then answer."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from typing import Any, TypeVar

from velopt.concurrency.respond_then_refine.optimized import Refined

T = TypeVar("T")


async def complete(
    build: Callable[[Mapping[str, Any]], T], extras: Mapping[str, Callable[[], Awaitable[Any]]]
) -> AsyncGenerator[Refined[T], None]:
    """Yield the one complete answer. An extra that fails is left out."""
    results = await asyncio.gather(*(extra() for extra in extras.values()), return_exceptions=True)
    found = {
        name: result
        for name, result in zip(extras, results, strict=True)
        if not isinstance(result, BaseException)
    }
    yield Refined(build(found), (0, 0), final=True)
