"""The usual way: a trace event for every piece that passes."""

from __future__ import annotations

import time
from collections.abc import AsyncIterable, AsyncIterator, Callable
from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class PieceEvent:
    name: str
    number: int
    size: int
    after: float


async def trace_pieces(
    source: AsyncIterable[T],
    emit: Callable[[PieceEvent], object],
    *,
    name: str = "stream",
    size: Callable[[T], int] = len,  # type: ignore[assignment]
) -> AsyncIterator[T]:
    """Pass the pieces on, and call ``emit`` for each of them."""
    start, number = time.perf_counter(), 0
    async for piece in source:
        number += 1
        emit(PieceEvent(name, number, size(piece), time.perf_counter() - start))
        yield piece
