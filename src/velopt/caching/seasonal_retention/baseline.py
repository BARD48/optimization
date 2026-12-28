"""The usual way: the worth of an item fades with the time since its last use, and that is all."""

from __future__ import annotations

from collections.abc import Hashable, Mapping
from typing import TypeVar

K = TypeVar("K", bound=Hashable)


def ranked_by_decay(last_used: Mapping[K, float], now: float, half_life: float) -> list[K]:
    """The items, those that are most worth keeping first."""
    worth = {
        item: (0.5 ** (max(0.0, now - last) / half_life), last) for item, last in last_used.items()
    }
    return sorted(worth, key=worth.__getitem__, reverse=True)
