"""The usual way: send, and when refused, wait as long as told and send again."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Hashable
from typing import TypeVar

from velopt.concurrency.rate_window.optimized import QuotaRefused

T = TypeVar("T")


class RetryWhenRefused:
    """Learns of the quota only from refusals, one call at a time."""

    def __init__(self, *, max_refusals: int = 5, pause: float = 1.0) -> None:
        self._max_refusals, self._pause = max_refusals, pause

    async def call(self, target: Hashable, send: Callable[[], Awaitable[T]]) -> T:
        for _ in range(self._max_refusals):
            try:
                return await send()
            except QuotaRefused as refused:
                pause = self._pause if refused.retry_after is None else refused.retry_after
                await asyncio.sleep(pause)
        return await send()
