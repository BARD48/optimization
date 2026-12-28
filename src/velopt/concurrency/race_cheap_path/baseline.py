"""The usual way: try the shortcut, and only when it was of no use take the full way."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


async def race_verified(
    cheap: Callable[[], Awaitable[T]],
    full: Callable[[], Awaitable[T]],
    verify: Callable[[T], bool],
) -> T:
    """One after the other: a miss costs the time of both."""
    try:
        result = await cheap()
        if verify(result):
            return result
    except Exception:
        return await full()
    return await full()
