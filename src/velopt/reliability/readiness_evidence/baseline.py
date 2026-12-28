"""The usual way: every probe asks every dependency."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable


async def ready(checks: Iterable[Callable[[], Awaitable[object]]], timeout: float = 1.0) -> bool:
    """Whether all checks pass in time. A full pool and a dead server look the same."""
    try:
        async with asyncio.timeout(timeout):
            for check in checks:
                await check()
    except Exception:
        return False
    return True
