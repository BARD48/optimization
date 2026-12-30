"""Divide what was used by what was achieved, and by nothing else.

CPU seconds divided by requests looks better when requests fail early, better again when the
service was idle for less of the time, and wrong when a counter started over. Here only increases
of the counters within the measured time count, what the service uses while idle is taken off, and
only successes share the rest. Without a success there is no cost per success: ``None``, not 0.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise


@dataclass(frozen=True)
class CounterReading:
    """Two counters read at the same moment: ``used`` (CPU seconds, bytes, ...) and successes.

    ``at`` is in seconds on a clock that does not go backwards. Both counters only grow, except
    that they start again from zero when the service does.
    """

    at: float
    used: float
    successes: float


@dataclass(frozen=True)
class SuccessCost:
    """``cost`` is ``None`` when it is undefined; ``reason`` then says why."""

    cost: float | None
    used: float
    idle: float
    successes: float
    resets: int
    reason: str = ""


def _increase(values: Sequence[float]) -> tuple[float, int]:
    """How much a counter grew in all, and how often it started over.

    After a restart the counter shows what was counted since. What it counted between the last
    reading and the restart is lost.
    """
    grown, resets = 0.0, 0
    for before, after in pairwise(values):
        if after < before:
            grown, resets = grown + after, resets + 1
        else:
            grown += after - before
    return grown, resets


def _seconds(readings: Sequence[CounterReading]) -> float:
    if len(readings) < 2:
        raise ValueError("at least two readings are needed to see an increase")
    if any(after.at <= before.at for before, after in pairwise(readings)):
        raise ValueError("readings must be in the order of time")
    return readings[-1].at - readings[0].at


def idle_rate(readings: Sequence[CounterReading]) -> float:
    """Use per second over readings from a time without load."""
    seconds = _seconds(readings)
    return _increase([reading.used for reading in readings])[0] / seconds


def cost_per_success(
    readings: Sequence[CounterReading], *, idle_per_second: float = 0.0
) -> SuccessCost:
    """Use per success between the first and the last reading.

    ``idle_per_second`` is what the service uses without any load, see :func:`idle_rate`. The cost
    of failed operations is shared by the successful ones, because it had to be paid as well.
    """
    if idle_per_second < 0:
        raise ValueError("idle_per_second must not be negative")
    idle = idle_per_second * _seconds(readings)
    used, resets = _increase([reading.used for reading in readings])
    successes, other_resets = _increase([reading.successes for reading in readings])
    cost, reason = None, ""
    if successes <= 0:
        reason = "nothing succeeded"
    elif used < idle:
        reason = "less was used than idling alone explains: measure the idle rate again"
    else:
        cost = (used - idle) / successes
    return SuccessCost(cost, used, idle, successes, max(resets, other_resets), reason)
