"""The usual ways: never look, or look now and then."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from velopt.concurrency.cancel_on_disconnect.optimized import ClientChannel, ClientGone

T = TypeVar("T")


async def run_to_the_end(client: ClientChannel, work: Callable[[], Awaitable[T]]) -> T:
    """What a plain handler does. The departure is noticed when the answer is sent, or never."""
    return await work()


async def run_and_ask(
    client: ClientChannel, work: Callable[[], Awaitable[T]], *, every: float = 1.0
) -> T:
    """Ask every few seconds whether the client is still there."""
    working = asyncio.ensure_future(work())
    try:
        while not working.done():
            await asyncio.wait({working}, timeout=every)
            if not working.done() and await _has_left(client):
                raise ClientGone("the client left before the answer was ready")
        return working.result()
    finally:
        working.cancel()
        await asyncio.wait({working})


async def _has_left(client: ClientChannel) -> bool:
    try:
        async with asyncio.timeout(0):
            await client.gone()
    except TimeoutError:
        return False
    return True
