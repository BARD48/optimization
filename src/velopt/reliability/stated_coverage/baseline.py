"""The usual way: ask the store if it is on, and show zero if it is not."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date


def total_or_zero(enabled: bool, read: Callable[[date, date], int], start: date, end: date) -> int:
    """The number is shown under the asked period, whatever the store holds of it."""
    if not enabled:
        return 0
    try:
        return read(start, end)
    except Exception:
        return 0
