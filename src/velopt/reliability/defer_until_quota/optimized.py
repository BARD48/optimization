"""Ask for the remaining allowance before the expensive step, and wait for the next period.

Work whose owner has used up the allowance of the day or month is otherwise prepared at full cost,
refused, retried, and in the end counted as failed although nothing is wrong with it. Here it is
moved to the start of the next period. Nothing failed, so no attempt is to be charged.
"""

from __future__ import annotations

import hashlib
import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from typing import TypeVar

T = TypeVar("T")


class QuotaExhausted(Exception):
    """Raise this from the step when the allowance turns out to be used up after all."""


@dataclass(frozen=True)
class Deferred:
    """Do not fail the job and do not charge an attempt: set it to run at ``until``."""

    until: float
    reason: str  #: ``"used up"`` or ``"unreadable"``


class QuotaDeferral:
    """Decides, per owner, whether to do the work now or when the allowance is new.

    ``remaining(owner)`` is a cheap read of what is left. An exception, ``None`` or NaN means that
    it cannot be read; then ``when_unreadable`` decides: ``"run"`` does the work (the step itself
    will refuse if it must), ``"wait"`` looks again in ``unreadable_wait`` seconds.

    A period is a calendar ``"day"`` or ``"month"`` in the time zone ``tz``, so a day with a clock
    change has 23 or 25 hours. Owners restart at their own, fixed distance from its start, spread
    over ``spread`` seconds. Owners are judged one by one. No state, so thread-safe if
    ``remaining`` is.
    """

    def __init__(
        self,
        remaining: Callable[[str], float | None],
        *,
        tz: tzinfo,
        period: str = "day",
        spread: float = 600.0,
        when_unreadable: str = "run",
        unreadable_wait: float = 300.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if period not in ("day", "month"):
            raise ValueError("period must be 'day' or 'month'")
        if when_unreadable not in ("run", "wait"):
            raise ValueError("when_unreadable must be 'run' or 'wait'")
        if not 0 <= spread < 86400 or not unreadable_wait > 0:
            raise ValueError("spread must be within a day and unreadable_wait positive")
        self._remaining = remaining
        self.tz, self.period, self.spread = tz, period, spread
        self.when_unreadable, self.unreadable_wait = when_unreadable, unreadable_wait
        self._clock = clock

    def next_start(self, now: float | None = None) -> float:
        """The first moment of the period after the one that holds ``now``."""
        now = self._clock() if now is None else now
        today = datetime.fromtimestamp(now, self.tz).date()
        if self.period == "day":
            first = today + timedelta(days=1)
        else:
            first = date(today.year + today.month // 12, today.month % 12 + 1, 1)
        return datetime(first.year, first.month, first.day, tzinfo=self.tz).timestamp()

    def restart_at(self, owner: str, now: float | None = None) -> float:
        """The next start plus the owner's own place in the spread."""
        digest = hashlib.blake2b(owner.encode("utf-8", "surrogatepass"), digest_size=8).digest()
        return self.next_start(now) + int.from_bytes(digest, "big") / 2**64 * self.spread

    def check(self, owner: str, *, need: float = 1) -> Deferred | None:
        """``None``: do the work now. Call it before anything costly is prepared."""
        try:
            left = self._remaining(owner)
        except Exception:
            left = None
        if left is None or math.isnan(left):
            if self.when_unreadable == "run":
                return None
            return Deferred(self._clock() + self.unreadable_wait, "unreadable")
        if left >= need:
            return None
        return Deferred(self.restart_at(owner), "used up")

    def run(self, owner: str, step: Callable[[], T], *, need: float = 1) -> T | Deferred:
        """Check, then ``step()``. A :class:`QuotaExhausted` from the step defers as well, since
        others may have used the rest in between. Other errors are raised as usual."""
        deferred = self.check(owner, need=need)
        if deferred is not None:
            return deferred
        try:
            return step()
        except QuotaExhausted:
            return Deferred(self.restart_at(owner), "used up")
