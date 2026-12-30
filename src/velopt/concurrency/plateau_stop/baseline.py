"""The usual way: a fixed number of rounds, and the last version is the answer."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from velopt.concurrency.plateau_stop.optimized import Repaired

V = TypeVar("V")


def fixed_rounds(
    version: V,
    repair: Callable[[V], V],
    failures: Callable[[V], int],
    *,
    rounds: int = 20,
) -> Repaired[V]:
    """Repair until nothing fails or the rounds are spent."""
    count, done = failures(version), 0
    while count and done < rounds:
        version = repair(version)
        done += 1
        count = failures(version)
    return Repaired(version, count, done, done, "round limit" if count else "no failures")
