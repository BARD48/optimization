"""The usual way: every job starts when the period begins, at the full minute or hour."""

from __future__ import annotations

import math


def next_run(identity: str, period: int, now: float) -> int:
    return (math.floor(now) // period + 1) * period
