"""The usual way: when the preparation runs too long, start over without it."""

from __future__ import annotations

from collections.abc import AsyncGenerator, AsyncIterable, Callable
from typing import Any

from velopt.reliability.closed_preparation.optimized import Chunk, close_preparation


def start_over(
    start: Callable[[bool], AsyncIterable[Chunk]], **options: Any
) -> AsyncGenerator[str, None]:
    """The same budgets and the same separation, but what was prepared is thrown away."""
    return close_preparation(start, None, **options)
