"""The usual way: the caller holds the connection open and sends again after a time-out."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Held:
    """``result`` is ``None`` when every attempt ran out of the caller's patience."""

    result: Any
    works: int
    seconds_held: float


def hold_open(
    work: Callable[[Any], Any],
    payload: Any,
    *,
    seconds: float,
    patience: float,
    attempts: int = 3,
) -> Held:
    """Simulates a request that takes ``seconds`` against a caller with ``patience``.

    The server does not know that the caller has left, so every attempt does the work again.
    """
    held = 0.0
    for attempt in range(1, attempts + 1):
        result = work(payload)
        if seconds <= patience:
            return Held(result, attempt, held + seconds)
        held += patience
    return Held(None, attempts, held)
