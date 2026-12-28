"""The usual way: wait for the whole text, then cut it up and run the next stage."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import AsyncGenerator, AsyncIterable, Awaitable, Callable
from typing import TypeVar

from velopt.concurrency.pipelined_pieces.optimized import Correction, Piece, sentence_end

R = TypeVar("R")


async def whole_first(
    stage: Callable[[str], Awaitable[R]],
    source: AsyncIterable[str | Correction],
    *,
    closed_end: Callable[[str], int] = sentence_end,
    in_flight: int = 3,
) -> AsyncGenerator[Piece[R], None]:
    """Nothing reaches the stage before the source has ended, but then it runs in parallel too."""
    text = ""
    async for part in source:
        text = text[: part.keep] + part.text if isinstance(part, Correction) else text + part
    texts: deque[str] = deque()
    while text:
        end = closed_end(text) or len(text)
        texts.append(text[:end])
        text = text[end:]
    running: deque[tuple[str, asyncio.Future[R]]] = deque()
    try:
        while texts or running:
            while texts and len(running) < in_flight:
                piece = texts.popleft()
                running.append((piece, asyncio.ensure_future(stage(piece))))
            piece, task = running[0]
            yield Piece(piece, await task)
            running.popleft()
    finally:
        for _, task in running:
            task.cancel()
        await asyncio.gather(*(task for _, task in running), return_exceptions=True)
