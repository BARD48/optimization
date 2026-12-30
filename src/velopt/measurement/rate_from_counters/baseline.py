"""The usual way: add up all counters and take the difference to the sum before."""

from __future__ import annotations

from collections.abc import Mapping


class RateOfSum:
    def __init__(self) -> None:
        self._last: tuple[float, float] | None = None

    def update(self, readings: Mapping[str, float], at: float) -> float | None:
        """The rate, or ``None`` for the first reading. A sum that shrinks is taken for no rate."""
        total, last = sum(readings.values()), self._last
        self._last = (at, total)
        if last is None:
            return None
        return max(0.0, (total - last[1]) / (at - last[0]))
