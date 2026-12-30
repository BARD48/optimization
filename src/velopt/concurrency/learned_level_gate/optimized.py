"""A gate for an input that is always open: it learns how loud the main source usually is.

A new onset is held for a few frames. If it stays clearly below the usual level of the main
source, it is taken for background and dropped, before it starts any expensive work. Otherwise it
goes on with its held frames, so nothing of its beginning is lost.
"""

from __future__ import annotations

import math
import statistics
from collections import deque
from dataclasses import dataclass
from typing import Generic, TypeVar

P = TypeVar("P")


@dataclass
class GateCounts:
    """``passed`` and ``dropped`` are frames; the others are onsets and falls of the level."""

    passed: int = 0
    dropped: int = 0
    accepted: int = 0
    rejected: int = 0
    falls: int = 0


class LevelGate(Generic[P]):
    """Give every frame, silent ones too, to :meth:`push`; it returns those that pass now.

    A frame is *active* if its level is above ``quiet`` and above ``noise_ratio`` times the noise
    floor learned from quiet frames. It is *strong* if it is also at least ``keep`` times the
    learned level of the main source.

    Until ``learn`` pieces of speech have been measured, every frame passes at once. After that an
    active onset is held until it has ``confirm`` strong frames (it passes, held frames first) or
    ``hold`` frames or a quiet one (rejected). A rejected run that goes on still opens at
    ``confirm`` strong frames in a row. An accepted run ends after ``hang`` frames without a
    strong one; these still pass. So a frame is delayed by at most ``hold - 1`` frames.

    The main level is the median of the last ``history`` measurements (the median of the strong
    frames of a run, or of each ``measure`` of them); one measurement can differ from the level by
    at most the factor ``max_step``. After every ``patience`` rejections with no onset accepted in
    between, all measurements are multiplied by ``fall``; a rejected run that lasts counts again
    every ``measure`` frames. So a weaker source is not shut out for ever, and neither is a
    steady background that is alone. Memory is bounded. Not thread-safe.
    """

    def __init__(
        self,
        *,
        quiet: float,
        noise_ratio: float = 2.0,
        keep: float = 0.4,
        confirm: int = 3,
        hold: int = 8,
        hang: int = 15,
        learn: int = 3,
        history: int = 9,
        max_step: float = 1.5,
        patience: int = 3,
        fall: float = 0.7,
        measure: int = 50,
    ) -> None:
        if not (quiet >= 0 and noise_ratio >= 1 and 0 < keep <= 1 and 0 < fall < 1):
            raise ValueError("need quiet >= 0, noise_ratio >= 1, 0 < keep <= 1 and 0 < fall < 1")
        if not 1 <= confirm <= min(hold, measure) or hang < 1 or patience < 1:
            raise ValueError("need 1 <= confirm <= hold and measure, hang and patience >= 1")
        if not 1 <= learn <= history or not max_step > 1:
            raise ValueError("need 1 <= learn <= history and max_step > 1")
        self._quiet, self._noise_ratio, self._keep = quiet, noise_ratio, keep
        self._confirm, self._hold, self._hang = confirm, hold, hang
        self._learn, self._max_step, self._patience = learn, max_step, patience
        self._fall, self._measure = fall, measure
        self._history: deque[float] = deque(maxlen=history)
        self._levels: list[float] = []  # strong frames not yet measured
        self._held: list[tuple[float, P]] = []
        self._state = "idle"  # idle, holding, open, rejected
        self._strong = self._weak = self._in_rejected = self._in_a_row = 0
        self._measured = 0
        self.noise = 0.0
        self.counts = GateCounts()

    @property
    def learned(self) -> bool:
        return self._measured >= self._learn

    @property
    def level(self) -> float | None:
        """The usual level of the main source, ``None`` before the first measurement."""
        return statistics.median(self._history) if self._history else None

    @property
    def held(self) -> int:
        """Frames taken in and not yet passed or dropped."""
        return len(self._held)

    def push(self, level: float, payload: P) -> list[P]:
        if not (level >= 0 and math.isfinite(level)):
            raise ValueError("a level must be a finite number, not negative")
        active = level > max(self._quiet, self.noise * self._noise_ratio)
        if not active and self._state != "open":
            self.noise = level if not self.noise else self.noise + 0.05 * (level - self.noise)
        usual = self.level
        strong = active and (not self.learned or usual is None or level >= self._keep * usual)
        if not self.learned:
            if self._state == "idle" and active:
                self._open()
            if self._state == "open":
                self._follow(level, strong)
            self.counts.passed += 1
            return [payload]
        if self._state == "open":
            self._follow(level, strong)
            self.counts.passed += 1
            return [payload]
        if not active:
            if self._state == "holding":
                self._reject()
            self._drop(1)
            self._state = "idle"
            return []
        if self._state == "idle":
            self._state, self._strong = "holding", 0
        if self._state == "holding":
            self._held.append((level, payload))
            self._strong += strong
            if self._strong >= self._confirm:
                return self._release()
            if len(self._held) >= self._hold:
                self._reject()
                self._state, self._in_rejected = "rejected", 0
            return []
        return self._while_rejected(level, payload, strong)

    def finish(self) -> None:
        """The input has ended: an onset that is still held is dropped, a run is measured."""
        self._drop(0)
        self._take_measurement()
        self._state = "idle"

    def _while_rejected(self, level: float, payload: P, strong: bool) -> list[P]:
        self._in_rejected += 1
        if strong:
            self._held.append((level, payload))
            if len(self._held) >= self._confirm:
                return self._release()
        else:
            self._drop(1)
        if self._in_rejected % self._measure == 0:
            self._count_rejection()
        return []

    def _open(self) -> None:
        self._state, self._weak, self._in_a_row = "open", 0, 0
        self.counts.accepted += 1

    def _release(self) -> list[P]:
        held, self._held = self._held, []
        self._open()
        for level, _ in held:
            usual = self.level
            self._follow(level, usual is not None and level >= self._keep * usual)
        self.counts.passed += len(held)
        return [payload for _, payload in held]

    def _follow(self, level: float, strong: bool) -> None:
        if strong:
            self._weak = 0
            self._levels.append(level)
            if len(self._levels) >= self._measure:
                self._take_measurement()
            return
        self._weak += 1
        if self._weak >= self._hang:
            self._take_measurement()
            self._state = "idle"

    def _take_measurement(self) -> None:
        if len(self._levels) >= self._confirm:
            value = statistics.median(self._levels)
            usual = self.level
            if self.learned and usual is not None:
                value = min(max(value, usual / self._max_step), usual * self._max_step)
            self._history.append(value)
            self._measured = min(self._measured + 1, self._learn)
        self._levels.clear()

    def _drop(self, more: int) -> None:
        """Drop what is held, and ``more`` frames that were never held."""
        self.counts.dropped += len(self._held) + more
        self._held.clear()

    def _reject(self) -> None:
        self._drop(0)
        self.counts.rejected += 1
        self._count_rejection()

    def _count_rejection(self) -> None:
        self._in_a_row += 1
        if self._in_a_row % self._patience == 0:
            self.counts.falls += 1
            lowered = [value * self._fall for value in self._history]
            self._history.clear()
            self._history.extend(lowered)
