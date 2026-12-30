"""The usual way: an alarm when the processor is busy."""

from __future__ import annotations

from collections.abc import Callable

from velopt.concurrency.pressure_signal.optimized import PressureReading


class UseThreshold:
    """Pressed above ``high``, a share of the processor time. It says nothing about waiting."""

    def __init__(self, read_use: Callable[[], float], *, high: float = 0.85) -> None:
        self._read_use, self._high = read_use, high

    def waited(self, seconds: float) -> None:
        del seconds  # the use of the processor is all this one looks at

    def check(self) -> PressureReading:
        strain = self._read_use() / self._high
        return PressureReading(strain, strain >= 1, {}, None)
