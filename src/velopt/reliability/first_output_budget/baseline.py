"""The usual way: one large cap for everything, and another try when nothing came of it."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterable, Callable
from contextlib import aclosing
from typing import Any, TypeVar

from velopt.reliability.first_output_budget.optimized import OutputCut

T = TypeVar("T")


async def one_cap(
    open_stream: Callable[[bool], AsyncIterable[T]],
    useful: Callable[[T], bool],
    *,
    total_seconds: float,
) -> AsyncGenerator[T, None]:
    """Each of the two attempts may use the whole cap before anybody notices."""
    loop = asyncio.get_running_loop()
    for optional_phase in (True, False):
        until, started = loop.time() + total_seconds, False
        stream: Any = open_stream(optional_phase)
        async with aclosing(stream):
            try:
                while True:
                    async with asyncio.timeout_at(until):
                        item = await anext(stream)
                    started = started or useful(item)
                    if started:
                        yield item
            except StopAsyncIteration:
                if started:
                    return
            except TimeoutError:
                if started:
                    raise OutputCut("seconds", started=True) from None
    raise OutputCut("seconds", started=False)
