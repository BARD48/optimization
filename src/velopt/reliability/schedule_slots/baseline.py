"""The usual way: run, sleep for the interval, run again; in every process."""

from __future__ import annotations

from collections.abc import Callable

from velopt.reliability.schedule_slots.optimized import SlotClaim


class SleepLoop:
    """What ``while True: run(); sleep(period)`` does, in a form that can be asked."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._wakes: dict[str, float] = {}

    def claim(self, job: str, period: int, *, offset: int = 0) -> SlotClaim | None:
        """Due when this process has slept long enough. It knows nothing of the others."""
        now = self._clock()
        if now < self._wakes.get(job, now):
            return None
        return SlotClaim(job, int(now), 0, period, offset, "")

    def finish(self, claim: SlotClaim) -> bool:
        """The sleep begins when the work is done, so its duration is added to every period."""
        self._wakes[claim.job] = self._clock() + claim.period
        return True
