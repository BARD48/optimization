"""A status row that is written when it says something new.

A worker that reports "idle" every second writes the same row 86,400 times a day. Leaving out
the repeats must not make a dead worker look like a quiet one, so the status is also repeated
after a fixed longest silence. The reader knows that time and needs nothing else to tell
"nothing new" from "nobody there".
"""

from __future__ import annotations

import time
from collections.abc import Callable
from copy import deepcopy
from typing import Generic, TypeVar

S = TypeVar("S")


class StatusWriter(Generic[S]):
    """Decides at every tick whether ``write(status)`` has to be called.

    ``write`` stores the status together with the current time, best taken from the database, and
    commits. A new writer knows nothing about the stored row, so its first report is always
    written: after a restart the reader sees at once that somebody is there again.

    For one thread at a time. ``clock`` must never go back.
    """

    def __init__(
        self,
        write: Callable[[S], object],
        *,
        longest_silence: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if longest_silence <= 0:
            raise ValueError("longest_silence must be positive")
        self._write, self._clock = write, clock
        self._longest_silence = longest_silence
        self._last: tuple[S, float] | None = None

    def report(self, status: S) -> bool:
        """Write ``status`` if it differs from the last one, or if that is old; say whether.

        Values are compared with ``==``. An error of ``write`` is raised, and because nobody knows
        then what is stored, the next report is written in any case.
        """
        now = self._clock()
        if self._last is not None:
            stored, at = self._last
            if status == stored and now - at < self._longest_silence:
                return False
        self._last = None
        self._write(status)
        # A copy: the caller may change the same dictionary and report it again.
        self._last = (deepcopy(status), now)
        return True


def is_silent(age: float, *, longest_silence: float, tick: float, margin: float = 5.0) -> bool:
    """Whether a status written ``age`` seconds ago means that its writer has stopped.

    ``tick`` is the time between two reports: a repeat is due at the first tick after
    ``longest_silence``. ``margin`` allows for a slow write or a late tick.
    """
    if min(longest_silence, tick) <= 0 or margin < 0:
        raise ValueError("times must be positive, and margin not negative")
    return age > longest_silence + tick + margin
