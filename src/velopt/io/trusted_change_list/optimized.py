"""Believe the change dates of a listing, but only where they have proved right.

A site map, a feed or a folder listing says when each item changed last. If that is true, most
items need no visit. Some sources never update the dates, though, and others invent them. So the
dates of each source are compared with what its items really did, until there is enough evidence.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

Stated = str | date | datetime | None

_DAY = 86_400
#: Without a time zone a date can start this much earlier than in UTC, and end this much later.
_EAST, _WEST = 14 * 3600, 12 * 3600


def _claimed(stated: Stated) -> tuple[float, float] | None:
    """The earliest and latest moment a stated date can mean, or ``None`` if it says nothing."""
    moment = stated
    if isinstance(moment, str):
        text = moment.strip()
        try:
            moment = date.fromisoformat(text)
        except ValueError:
            try:
                moment = datetime.fromisoformat(text)
            except ValueError:
                return None
    if moment is None:
        return None
    if not isinstance(moment, datetime):
        moment = datetime(moment.year, moment.month, moment.day)
    try:
        aware = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
        start = aware.timestamp()
    except (OverflowError, ValueError):
        return None
    # Many sources write midnight when all they know is the day.
    whole_day = (moment.hour, moment.minute, moment.second, moment.microsecond) == (0, 0, 0, 0)
    end = start + (_DAY if whole_day else 1)
    return (start, end) if moment.tzinfo else (start - _EAST, end + _WEST)


@dataclass
class _Evidence:
    """What was seen of one source since the last contradiction."""

    agreed: int = 0
    changes: int = 0


class ChangeListTrust:
    """Decides which items of a listing need a visit. Times are seconds since 1970, in UTC.

    For each item in turn, ask :meth:`must_fetch`; after a visit, tell :meth:`learn` whether its
    content was another than at the visit before. An item whose stated change lies clearly before
    the last visit is left out, if the source is trusted.

    A source is trusted once ``min_sample`` visits agreed with its dates, and ``min_changes`` of
    them were changes that the date announced: dates that never move agree with content that never
    changes, which proves nothing. The first change that a date did not announce takes the trust
    away, and the evidence is collected anew.

    Every item is visited at least each ``recheck_after`` seconds, whatever its date says. That is
    how a source is caught that stops telling the truth, and how long that can take at most.
    ``tolerance`` is how far the clock of a source may be off.

    No clock, no network and no list of items inside. Not safe for threads that share one object;
    in async code it is, because nothing here waits.
    """

    def __init__(
        self,
        *,
        min_sample: int = 20,
        min_changes: int = 2,
        recheck_after: float = 30 * _DAY,
        tolerance: float = 300,
        state: Mapping[str, Any] | None = None,
    ) -> None:
        if min_sample < 1 or not 1 <= min_changes <= min_sample:
            raise ValueError("min_sample >= min_changes >= 1 is needed")
        if not recheck_after > 0 or not tolerance >= 0:
            raise ValueError("recheck_after must be positive and tolerance not negative")
        self._min_sample = min_sample
        self._min_changes = min_changes
        self._recheck_after = recheck_after
        self._tolerance = tolerance
        self._sources: dict[str, _Evidence] = {}
        try:
            for source, (agreed, changes) in (state or {}).items():
                self._sources[source] = _Evidence(int(agreed), int(changes))
        except (TypeError, ValueError) as error:
            raise ValueError(f"this is not a saved state: {error}") from None

    def trusts(self, source: str) -> bool:
        """Whether the dates of ``source`` are believed at the moment."""
        seen = self._sources.get(source, _Evidence())
        return seen.agreed >= self._min_sample and seen.changes >= self._min_changes

    def must_fetch(self, source: str, stated: Stated, last_fetch: float | None, now: float) -> bool:
        """``False`` only if a trusted source says that the item is as it was at the last visit.

        ``last_fetch`` is when that visit *began*, ``None`` if there was none. A date that cannot
        be read, that is missing, or that names the very day of the last visit is no answer.
        """
        if last_fetch is None or now - last_fetch >= self._recheck_after:
            return True
        return not (self.trusts(source) and self._announced(stated, last_fetch) is False)

    def learn(self, source: str, stated: Stated, last_fetch: float | None, changed: bool) -> None:
        """Compare a date with what a visit found. Pass what :meth:`must_fetch` was given.

        ``changed`` says whether the content differs from the visit at ``last_fetch``.
        """
        if last_fetch is None:
            return
        announced = self._announced(stated, last_fetch)
        if announced is None:
            return
        seen = self._sources.setdefault(source, _Evidence())
        if changed and not announced:
            self._sources[source] = _Evidence()
        elif changed == announced:
            seen.agreed += 1
            seen.changes += changed
        # A change that was announced and did not happen costs a visit but hides nothing.

    def forget(self, source: str) -> None:
        """Drop the evidence about a source, for example one that is no longer followed."""
        self._sources.pop(source, None)

    def state(self) -> dict[str, list[int]]:
        """The evidence as plain JSON types, to be passed as ``state`` after a restart."""
        return {source: [seen.agreed, seen.changes] for source, seen in self._sources.items()}

    def _announced(self, stated: Stated, last_fetch: float) -> bool | None:
        """Whether the date says "changed since": yes, no, or ``None`` when it cannot be told."""
        claimed = _claimed(stated)
        if claimed is None:
            return None
        earliest, latest = claimed
        if earliest - self._tolerance > last_fetch:
            return True
        return False if latest + self._tolerance <= last_fetch else None
