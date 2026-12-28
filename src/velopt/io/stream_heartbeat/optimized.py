"""Say "still here" on a stream that is silent, so that nobody in between hangs up.

Proxies, load balancers and browsers close a connection on which nothing moves for a while. A
stream whose next item takes longer to compute dies although nothing is wrong. A small message
that the receiver ignores, sent after each stretch of silence, keeps it open.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator
from typing import Any, TypeVar

T = TypeVar("T")
_END: Any = object()


async def with_heartbeat(
    source: AsyncIterable[T], interval: float, beat: T
) -> AsyncGenerator[T, None]:
    """Yield the items of ``source`` unchanged and in order, and ``beat`` after each silence.

    ``beat`` is sent whenever ``interval`` seconds have passed without an item, counted from the
    moment the consumer asks for the next one. The read that is waiting meanwhile goes on; it is
    never cancelled by a beat, so no item can get lost. For server-sent events a beat is a
    comment, ``": still here\\n\\n"``.

    When the consumer stops, is cancelled or the source fails, the waiting read is cancelled and
    the source is closed. Use ``contextlib.aclosing`` so that this happens at once.
    """
    if interval <= 0:
        raise ValueError("interval must be positive")
    items = aiter(source)
    waiting: asyncio.Task[T] | None = None
    try:
        while True:
            waiting = asyncio.create_task(_next(items))
            while not (await asyncio.wait({waiting}, timeout=interval))[0]:
                yield beat
            item = waiting.result()
            if item is _END:
                return
            yield item
    finally:
        if waiting is not None:
            waiting.cancel()
            await asyncio.gather(waiting, return_exceptions=True)
        close = getattr(items, "aclose", None)
        if close is not None:
            await close()


async def _next(items: AsyncIterator[T]) -> T:
    """The next item or ``_END``, because a task cannot end with ``StopAsyncIteration``."""
    try:
        return await anext(items)
    except StopAsyncIteration:
        return _END  # type: ignore[no-any-return]
