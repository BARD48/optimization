"""Visit each page as often as it changes: longer pauses while it stays the same, shorter after.

One interval for all pages is too long for the few that change every hour and too short for the
many that never do. The pages themselves show which is which: each visit either finds a change or
does not.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Visit:
    """When ``key`` is due next, and the interval that led there. Store it between runs."""

    key: str
    interval: float
    due: float


@dataclass(frozen=True)
class RevisitPlanner:
    """Plans the next visit from the result of the last. Pure arithmetic: it has no clock.

    The interval grows by the factor ``grow`` after a visit without a change, shrinks by
    ``shrink`` after one with a change, and stays within ``shortest`` and ``longest``. All times
    are in one unit of your choice, for example seconds.

    ``spread`` takes up to that share off each pause, a fixed amount per key, so that pages that
    were added together do not stay due together. The result is the same on every machine.
    """

    shortest: float
    longest: float
    grow: float = 1.5
    shrink: float = 0.5
    spread: float = 0.1

    def __post_init__(self) -> None:
        if not 0 < self.shortest <= self.longest:
            raise ValueError("0 < shortest <= longest is needed")
        if self.grow < 1 or not 0 < self.shrink <= 1 or not 0 <= self.spread < 1:
            raise ValueError("grow >= 1, 0 < shrink <= 1 and 0 <= spread < 1 are needed")

    def first(self, key: str, now: float, interval: float) -> Visit:
        """Plan a new page: somewhere within the first ``interval``, evenly spread by its key."""
        interval = self._bounded(interval)
        return Visit(key, interval, now + interval * _share(key))

    def after(self, visit: Visit, now: float, changed: bool | None) -> Visit:
        """Plan the visit after the one that was made at ``now``.

        ``changed`` is ``None`` when it could not be told, for example because the page did not
        answer: the interval then stays as it is.
        """
        factor = 1.0 if changed is None else self.shrink if changed else self.grow
        interval = self._bounded(visit.interval * factor)
        pause = max(self.shortest, interval * (1 - self.spread * _share(visit.key)))
        return replace(visit, interval=interval, due=now + pause)

    def _bounded(self, interval: float) -> float:
        return min(self.longest, max(self.shortest, interval))


def _share(key: str) -> float:
    """A number from 0 up to 1 that depends on the key alone, unlike ``hash`` of a string."""
    return int.from_bytes(hashlib.blake2b(key.encode(), digest_size=6).digest(), "big") / 2**48
