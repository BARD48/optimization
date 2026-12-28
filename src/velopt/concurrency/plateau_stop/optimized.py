"""End a repair loop on a plateau, and keep the best version instead of the last.

A loop that fixes failures one round at a time can reach a point where it breaks as much as it
repairs. Stop when the failure count has not fallen below its lowest value for some rounds, and
return the version that had that value, which is not necessarily the latest.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

V = TypeVar("V")


@dataclass(frozen=True)
class Repaired(Generic[V]):
    """``reason`` is ``no failures``, ``plateau`` or ``round limit``.

    ``best_round`` 0 is the version that was there before any repair.
    """

    best: V
    failures: int
    best_round: int
    rounds: int
    reason: str


class PlateauStop(Generic[V]):
    """Stops after ``patience`` rounds without a new lowest failure count.

    ``copy`` makes the kept version independent of later changes; pass ``copy=lambda v: v`` for
    immutable versions. A tie keeps the earlier version. ``failures`` must give the same count for
    the same version, or the comparison means nothing.
    """

    def __init__(
        self,
        *,
        patience: int = 3,
        max_rounds: int = 20,
        copy: Callable[[V], V] = copy.deepcopy,
    ) -> None:
        if patience < 1:
            raise ValueError("patience must be at least 1")
        if max_rounds < 0:
            raise ValueError("max_rounds must not be negative")
        self._patience = patience
        self._max_rounds = max_rounds
        self._copy = copy

    def run(
        self, version: V, repair: Callable[[V], V], failures: Callable[[V], int]
    ) -> Repaired[V]:
        """Repair until there is nothing to repair, the count stays put or the limit is reached.

        ``repair`` may change the version it is given and returns the new one. What ``repair`` or
        ``failures`` raise is raised.
        """
        lowest = self._count(failures, version)
        best, best_round, done = self._copy(version), 0, 0
        while lowest:
            if done - best_round >= self._patience:
                return Repaired(best, lowest, best_round, done, "plateau")
            if done >= self._max_rounds:
                return Repaired(best, lowest, best_round, done, "round limit")
            version = repair(version)
            done += 1
            count = self._count(failures, version)
            if count < lowest:
                lowest, best, best_round = count, self._copy(version), done
        return Repaired(best, 0, best_round, done, "no failures")

    @staticmethod
    def _count(failures: Callable[[V], int], version: V) -> int:
        count = failures(version)
        if count < 0:
            raise ValueError(f"a failure count cannot be {count}")
        return count
