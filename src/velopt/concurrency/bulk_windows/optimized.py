"""When bulk work may start: at the allowed hours, not during a pause, and now if it is urgent.

The hours are those of the clock on the wall in one time zone, also on the days on which that clock
is changed. The schedule only says whether another piece may start. What is running ends in peace.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta, tzinfo

EVERY_DAY = frozenset(range(7))

_DAY = timedelta(days=1)
_LOOK_AHEAD = 15  # days: a weekly window can fall out once, when the clock skips its hour
_FOR_EVER = datetime.max.replace(tzinfo=UTC)
_LONG_AGO = datetime.min.replace(tzinfo=UTC)


@dataclass(frozen=True)
class BulkWindow:
    """From ``start`` up to, but not including, ``end``, by the clock on the wall.

    An ``end`` that is not after ``start`` is on the next day; two equal times are 24 hours.
    ``days`` are the weekdays on which the window begins, with 0 for Monday.
    """

    start: time
    end: time
    days: Iterable[int] = EVERY_DAY

    def __post_init__(self) -> None:
        object.__setattr__(self, "days", frozenset(self.days))
        if self.start.tzinfo or self.end.tzinfo:
            raise ValueError("the times of a window have no zone; the schedule has one")
        if not self.days or not frozenset(self.days) <= EVERY_DAY:
            raise ValueError("days must be some of the numbers 0 (Monday) to 6")

    def covers(self, local: datetime) -> bool:
        """Whether the window is open when the clock on the wall shows ``local``."""
        now, today = local.time(), local.weekday() in frozenset(self.days)
        if self.start < self.end:
            return today and self.start <= now < self.end
        yesterday = (local.weekday() - 1) % 7 in frozenset(self.days)
        return (today and now >= self.start) or (yesterday and now < self.end)


class BulkSchedule:
    """Ask :meth:`is_open` before each piece of bulk work.

    A pause closes the schedule whatever else holds. Otherwise it is open during an override and in
    the allowed hours. ``zone`` is any ``tzinfo``, for example ``ZoneInfo("Europe/Paris")``.
    ``clock`` returns the present time with a zone.

    All methods may be called from any thread. Nothing here is stored: after a restart, a pause and
    an override are gone.
    """

    def __init__(
        self,
        windows: Iterable[BulkWindow],
        *,
        zone: tzinfo = UTC,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._windows, self._zone, self._clock = tuple(windows), zone, clock
        self._paused_until = self._override_until = _LONG_AGO

    def is_open(self) -> bool:
        """Whether another piece of bulk work may start now."""
        now = self._now()
        if now < self._paused_until:
            return False
        return now < self._override_until or self._in_hours(now)

    def next_opening(self) -> datetime | None:
        """The next moment at which work may start, in the schedule's zone; now if it is open.

        ``None`` if there is none as things are: no window, or a pause without an end.
        """
        start = max(self._now(), self._paused_until)
        if start == _FOR_EVER:
            return None
        opening: datetime | None = start
        if start >= self._override_until and not self._in_hours(start):
            moments = (*self._window_starts(start), *self._clock_changes(start))
            opening = min((m for m in moments if m > start and self._in_hours(m)), default=None)
        return None if opening is None else opening.astimezone(self._zone)

    def pause(self, until: datetime | None = None) -> None:
        """Close the schedule now, up to ``until`` or up to :meth:`resume`."""
        self._paused_until = _FOR_EVER if until is None else _in_utc(until)

    def resume(self) -> None:
        """End the pause. The allowed hours count again."""
        self._paused_until = _LONG_AGO

    def override(self, duration: timedelta) -> datetime:
        """Open the schedule for ``duration`` from now, whatever the hour. Returns the end.

        A new override replaces the old one; a duration of zero ends it.
        """
        if duration < timedelta(0):
            raise ValueError("duration must not be negative")
        self._override_until = self._now() + duration
        return self._override_until.astimezone(self._zone)

    async def wait_until_open(
        self,
        *,
        check_every: float = 30.0,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        """Return when work may start.

        Looks again every ``check_every`` seconds at the latest, so a pause, an override and a
        change of the system's clock are noticed.
        """
        if check_every <= 0:
            raise ValueError("check_every must be above 0")
        while not self.is_open():
            opening, wait = self.next_opening(), check_every
            if opening is not None:
                wait = min(wait, max(0.001, (opening - self._now()).total_seconds()))
            await sleep(wait)

    def _now(self) -> datetime:
        return _in_utc(self._clock())

    def _in_hours(self, moment: datetime) -> bool:
        local = moment.astimezone(self._zone)
        return any(window.covers(local) for window in self._windows)

    def _window_starts(self, after: datetime) -> Iterator[datetime]:
        today = after.astimezone(self._zone).date()
        for number in range(_LOOK_AHEAD + 1):
            for window in self._windows:
                start = datetime.combine(today + number * _DAY, window.start, self._zone)
                yield start.astimezone(UTC)
                yield start.replace(fold=1).astimezone(UTC)  # the hour that comes twice

    def _clock_changes(self, after: datetime) -> Iterator[datetime]:
        """The clock on the wall jumps at these moments, perhaps into a window."""

        def offset(moment: datetime) -> timedelta | None:
            return moment.astimezone(self._zone).utcoffset()

        for number in range(_LOOK_AHEAD):
            low, high = after + number * _DAY, after + (number + 1) * _DAY
            if offset(low) != offset(high):
                old = offset(low)
                while high - low > timedelta(seconds=1):
                    middle = low + (high - low) / 2
                    if offset(middle) == old:
                        low = middle
                    else:
                        high = middle
                yield high.replace(microsecond=0)  # zones change at whole seconds


def _in_utc(moment: datetime) -> datetime:
    if moment.utcoffset() is None:
        raise ValueError("a time without a zone does not say which moment it is")
    return moment.astimezone(UTC)
