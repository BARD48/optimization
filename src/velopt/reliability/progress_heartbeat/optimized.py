"""A job shows that it lives by getting on with its work, not by how long it has been running.

The worker reports from inside its loop: a counter for "still here" and one for "work done". There
is no timer behind it, so a loop that hangs falls silent. The watcher notes by its own clock when
it last saw each counter change, so the two sides need no common time.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Literal


@dataclass(frozen=True, slots=True)
class Pulse:
    """What the worker publishes and the watcher reads. Plain values, easy to store as a row."""

    run: str  # differs for each start of the job, so a restart is never taken for silence
    number: int
    done: int
    phase: Literal["running", "draining", "done"]


class JobPulse:
    """The worker's side. Call it from the code that does the work, never from a timer.

    ``publish`` puts a :class:`Pulse` where the watcher finds it. It is called in the thread of the
    caller, at most every ``every`` seconds, except that a new phase is published at once. If it
    raises, the job goes on: the pulse is counted in ``lost`` and the next one is sent when due.
    Thread-safe.
    """

    def __init__(
        self,
        publish: Callable[[Pulse], object],
        *,
        every: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if every < 0:
            raise ValueError("every must not be negative")
        self._publish, self._every, self._clock = publish, every, clock
        self._lock = threading.Lock()
        self._pulse = Pulse(uuid.uuid4().hex, 0, 0, "running")
        self._due = clock()
        self.lost = 0

    def advance(self, amount: int = 1) -> None:
        """``amount`` pieces of work are done."""
        self._beat(amount, None)

    def alive(self) -> None:
        """Nothing is done yet, but the work is not stuck: for the rounds of a long wait."""
        self._beat(0, None)

    def drain(self) -> None:
        """No new work is taken; what was begun is finished. Pulses go on as before."""
        self._beat(0, "draining")

    def finish(self) -> bool:
        """The job is over. ``False`` if this could not be published; it may be called again."""
        return self._beat(0, "done")

    def _beat(self, amount: int, phase: Literal["draining", "done"] | None) -> bool:
        with self._lock:
            last, now = self._pulse, self._clock()
            # The number changes only when it is sent. Work done in between goes out with it.
            send = phase is not None or now >= self._due
            self._pulse = pulse = Pulse(
                last.run, last.number + send, last.done + amount, phase or last.phase
            )
            if not send:
                return True
            self._due = now + self._every
            try:
                self._publish(pulse)
            except Exception:
                self.lost += 1
                return False
            return True


class JobState(Enum):
    WORKING = "working"
    #: It lives, but no work was done for long. A reason to look, not to stop it.
    SLOW = "slow"
    #: No sign of life. It hangs, or its process is gone.
    STALLED = "stalled"
    DRAINING = "draining"
    DONE = "done"


@dataclass(slots=True)
class _Seen:
    pulse: Pulse | None
    changed: float
    progressed: float


class PulseWatch:
    """The watcher's side: feed it what is stored, again and again, and ask for the state.

    ``stalled_after`` must leave room for several pulses and for the longest single step of the
    work; ``slow_after`` is longer. Thread-safe.
    """

    def __init__(
        self,
        *,
        stalled_after: float = 30.0,
        slow_after: float = 600.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not 0 < stalled_after <= slow_after:
            raise ValueError("stalled_after must be above 0 and at most slow_after")
        self._stalled_after, self._slow_after, self._clock = stalled_after, slow_after, clock
        self._seen: dict[str, _Seen] = {}
        self._lock = threading.Lock()

    def see(self, job: str, pulse: Pulse | None) -> JobState:
        """Note the latest pulse of a job, or ``None`` if it has none yet. Returns the state."""
        with self._lock:
            now = self._clock()
            seen = self._seen.get(job)
            if seen is None:
                seen = self._seen[job] = _Seen(pulse, now, now)
            elif pulse is not None and pulse != seen.pulse:
                before, seen.pulse, seen.changed = seen.pulse, pulse, now
                if before is None or (before.run, before.done) != (pulse.run, pulse.done):
                    seen.progressed = now
            return self._judge(seen, now)

    def state(self, job: str) -> JobState:
        """The state by what was seen so far. Raises ``KeyError`` for a job never seen."""
        with self._lock:
            return self._judge(self._seen[job], self._clock())

    def forget(self, job: str) -> None:
        """Stop watching a job."""
        with self._lock:
            self._seen.pop(job, None)

    def _judge(self, seen: _Seen, now: float) -> JobState:
        phase = seen.pulse.phase if seen.pulse else "running"
        if phase == "done":
            return JobState.DONE
        if now - seen.changed >= self._stalled_after:
            return JobState.STALLED
        if now - seen.progressed >= self._slow_after:
            return JobState.SLOW
        return JobState.DRAINING if phase == "draining" else JobState.WORKING
