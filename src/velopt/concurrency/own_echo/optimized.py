"""Tell the echo of one's own signal from real input, before an expensive judge is asked.

A system that sends while it listens receives its own output again, later and weaker. Two short
series of levels on one clock show it: the received series follows the sent one at some delay, and
nothing is left over when the best scaled copy is taken away. Only then is the input dropped.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum


class EchoVerdict(Enum):
    ECHO = "echo"
    OTHER = "other"
    UNDECIDED = "undecided"


@dataclass(frozen=True)
class EchoEvidence:
    """``delay`` is in frames. ``excess`` counts recent frames louder than the echo explains."""

    verdict: EchoVerdict
    delay: int | None = None
    gain: float = 0.0
    correlation: float = 0.0
    excess: int = 0
    frames: int = 0


class _Ring:
    """The newest ``size`` frames by number. A missing frame stays missing, it is not zero."""

    def __init__(self, size: int) -> None:
        self._slots: list[tuple[int, float] | None] = [None] * size
        self.newest: int | None = None

    def put(self, frame: int, level: float) -> None:
        if not (level >= 0 and math.isfinite(level)):
            raise ValueError("a level must be a finite number, not negative")
        if self.newest is not None and frame <= self.newest - len(self._slots):
            return  # too late to matter
        self._slots[frame % len(self._slots)] = (frame, level)
        self.newest = frame if self.newest is None else max(self.newest, frame)

    def get(self, frame: int) -> float | None:
        entry = self._slots[frame % len(self._slots)]
        return entry[1] if entry is not None and entry[0] == frame else None


class EchoCheck:
    """Levels of the sent and the received signal, one value for each frame of one clock.

    Give every frame, silent ones too: a frame that is missing is left out of the comparison.
    ``floor`` is the level of the receiver with nothing to hear, in the units of the levels.

    :meth:`judge` looks at the last ``window`` received frames at each delay from 0 to
    ``max_delay``. ``ECHO`` needs all of this: at least ``min_frames`` pairs; a sent series whose
    standard deviation is at least ``variation`` times its mean; a correlation of at least
    ``match``; and, of the last ``recent`` received frames, fewer than ``excess_limit`` louder
    than ``floor`` plus the scaled echo plus ``tolerance``. The scale is the lower quarter of the
    ratios, because other input only adds. Too little to compare is ``UNDECIDED``, else the
    answer is ``OTHER``. Whatever is not ``ECHO`` belongs to the judge.

    Memory is fixed. Not thread-safe.
    """

    def __init__(
        self,
        *,
        floor: float,
        window: int = 50,
        max_delay: int = 25,
        min_frames: int = 20,
        variation: float = 0.2,
        match: float = 0.9,
        tolerance: float = 0.35,
        recent: int = 10,
        excess_limit: int = 3,
    ) -> None:
        if not floor >= 0 or max_delay < 0 or not 2 <= min_frames <= window:
            raise ValueError("need floor >= 0, max_delay >= 0 and 2 <= min_frames <= window")
        if not (variation > 0 and 0 < match <= 1 and tolerance >= 0):
            raise ValueError("need variation > 0, 0 < match <= 1 and tolerance >= 0")
        if not 1 <= excess_limit <= recent <= window:
            raise ValueError("need 1 <= excess_limit <= recent <= window")
        self._floor, self._window, self._max_delay = floor, window, max_delay
        self._min_frames, self._variation, self._match = min_frames, variation, match
        self._tolerance, self._recent, self._excess_limit = tolerance, recent, excess_limit
        # One ring holds the window and the delay behind it, also if one side runs ahead.
        size = 2 * (window + max_delay)
        self._sent, self._received = _Ring(size), _Ring(size)

    def sent(self, frame: int, level: float) -> None:
        self._sent.put(frame, level)

    def received(self, frame: int, level: float) -> None:
        self._received.put(frame, level)

    def judge(self, *, near: int | None = None, spread: int = 2) -> EchoEvidence:
        """What the newest received frames are. ``near`` searches only that delay and ``spread``
        frames on each side, for example around the delay found last time.
        """
        newest = self._received.newest
        if newest is None:
            return EchoEvidence(EchoVerdict.UNDECIDED)
        low, high = 0, self._max_delay
        if near is not None:
            low, high = max(low, near - spread), min(high, near + spread)
        heard = [
            (frame, level)
            for frame in range(newest - self._window + 1, newest + 1)
            if (level := self._received.get(frame)) is not None
        ]
        best: tuple[float, int, list[tuple[int, float, float]]] | None = None
        most = 0
        for delay in range(low, high + 1):
            pairs = [
                (frame, sent, level)
                for frame, level in heard
                if (sent := self._sent.get(frame - delay)) is not None
            ]
            most = max(most, len(pairs))
            if len(pairs) < self._min_frames:
                continue
            found = _correlation(pairs, self._variation)
            if found is not None and (best is None or found > best[0]):
                best = (found, delay, pairs)
        if best is None:
            return EchoEvidence(EchoVerdict.UNDECIDED, frames=most)
        correlation, delay, pairs = best
        return self._explain(newest, correlation, delay, pairs)

    def _explain(
        self, newest: int, correlation: float, delay: int, pairs: list[tuple[int, float, float]]
    ) -> EchoEvidence:
        mean = sum(sent for _, sent, _ in pairs) / len(pairs)
        ratios = sorted(
            max(0.0, level - self._floor) / sent
            for _, sent, level in pairs
            if sent >= mean and sent > 0
        )
        gain = ratios[len(ratios) // 4] if ratios else 0.0
        excess = unpaired = 0
        for frame in range(newest - self._recent + 1, newest + 1):
            level = self._received.get(frame)
            if level is None or level <= self._floor:
                continue
            sent = self._sent.get(frame - delay)
            if sent is None:
                unpaired += 1
            elif level > self._floor + gain * sent * (1 + self._tolerance):
                excess += 1
        if excess >= self._excess_limit or correlation < self._match or gain <= 0:
            verdict = EchoVerdict.OTHER
        elif excess + unpaired >= self._excess_limit:
            verdict = EchoVerdict.UNDECIDED
        else:
            verdict = EchoVerdict.ECHO
        return EchoEvidence(verdict, delay, gain, correlation, excess, len(pairs))


def _correlation(pairs: list[tuple[int, float, float]], variation: float) -> float | None:
    """Pearson's, or ``None`` if the sent series is too flat or the received one constant."""
    count = len(pairs)
    mean_sent = sum(sent for _, sent, _ in pairs) / count
    mean_heard = sum(level for _, _, level in pairs) / count
    spread_sent = sum((sent - mean_sent) ** 2 for _, sent, _ in pairs)
    spread_heard = sum((level - mean_heard) ** 2 for _, _, level in pairs)
    if mean_sent <= 0 or math.sqrt(spread_sent / count) < variation * mean_sent:
        return None
    if spread_heard <= 1e-12 * count * mean_heard**2:
        return None
    product = sum((sent - mean_sent) * (level - mean_heard) for _, sent, level in pairs)
    return product / math.sqrt(spread_sent * spread_heard)
