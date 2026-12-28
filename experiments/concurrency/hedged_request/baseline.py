"""The usual way: one request, however long it takes."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


async def one_request(send: Callable[[], Awaitable[T]], *, delay: float) -> T:
    """``delay`` is only there so that both can be called alike."""
    return await send()
