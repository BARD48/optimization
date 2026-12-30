"""The usual way: rotate the variants, so that each one is first once."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypeVar

T = TypeVar("T")


def rotated_orders(variants: Sequence[T]) -> list[tuple[T, ...]]:
    """As many orders as ``balanced_orders`` returns: fair places, but always the same neighbour."""
    if not variants:
        raise ValueError("at least one variant")
    count = len(variants)
    turns = count if count % 2 == 0 or count == 1 else 2 * count
    return [
        tuple(variants[(place + turn) % count] for place in range(count)) for turn in range(turns)
    ]
