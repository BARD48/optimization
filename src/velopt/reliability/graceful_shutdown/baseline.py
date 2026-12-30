"""The usual way: close one thing after the other and hope that each of them returns."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable


async def close_all(steps: Iterable[Callable[[], Awaitable[object]]]) -> None:
    """The first error ends it, and a step that hangs is waited for without a limit."""
    for close in steps:
        await close()
