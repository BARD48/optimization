"""Time the same statement again and again on one session before a figure is believed.

A figure taken on new connections shows the first executions of a statement. Some states appear only
later: a server that switches from a plan for these values to one plan for all, a cache that fills,
a structure that grows with every call. So one long-lived session runs the same statement with the
same parameters many times, each repetition is timed, and the report says from which repetition on
it behaved differently from fresh sessions.
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Callable, Hashable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import TypeVar

S = TypeVar("S")


@dataclass(frozen=True)
class AgedReport:
    """Seconds on fresh sessions and, repetition by repetition, on one that lived on.

    ``changed_at`` is the first repetition, counted from 1, from which on the time stayed away from
    the fresh one; ``None`` if it did not. ``mark_changed_at`` is the first repetition whose mark
    was one that no fresh session had.
    """

    fresh: tuple[float, ...]
    aged: tuple[float, ...]
    changed_at: int | None
    mark_changed_at: int | None

    @property
    def fresh_median(self) -> float:
        return statistics.median(self.fresh)

    @property
    def usable_as_baseline(self) -> bool:
        """Whether the fresh figure also describes the session that has lived on."""
        return self.changed_at is None and self.mark_changed_at is None


def change_point(
    fresh: float, aged: Sequence[float], *, ratio: float = 1.5, window: int = 3
) -> int | None:
    """The first repetition (from 1) at which ``aged`` left ``fresh`` by ``ratio`` and stayed.

    Stayed means: that repetition, the median of it and the ``window - 1`` after it, and the median
    of everything from it on are all beyond the ratio, on the same side. So one slow run, or a few
    scattered ones, are no change. Nothing is reported in the last ``window - 1`` repetitions.
    """
    if fresh <= 0 or ratio <= 1 or window < 1:
        raise ValueError("fresh must be positive, ratio above 1 and window at least 1")
    for start in range(len(aged) - window + 1):
        points = (
            aged[start],
            statistics.median(aged[start : start + window]),
            statistics.median(aged[start:]),
        )
        if all(p >= fresh * ratio for p in points) or all(p <= fresh / ratio for p in points):
            return start + 1
    return None


def aged_vs_fresh(
    open_session: Callable[[], AbstractContextManager[S]],
    run: Callable[[S], object],
    *,
    repetitions: int = 20,
    fresh_sessions: int = 5,
    ratio: float = 1.5,
    window: int = 3,
    mark: Callable[[S], Hashable] | None = None,
    clock: Callable[[], float] = time.perf_counter,
) -> AgedReport:
    """Time ``run(session)`` on ``fresh_sessions`` new sessions and ``repetitions`` times on one.

    ``run`` must do the same statement with the same parameters every time and fetch its result;
    the data should not change meanwhile. ``mark``, called after each run and not timed, returns
    something to compare beside the time, such as the kind of plan the session used.

    ``open_session`` returns a context manager; every session is closed. Errors pass through.
    Sessions are used one after another in the calling thread.
    """
    if repetitions < window or fresh_sessions < 1:
        raise ValueError("repetitions must be at least window, fresh_sessions at least 1")

    def timed(session: S) -> tuple[float, Hashable]:
        start = clock()
        run(session)
        seconds = clock() - start
        return seconds, mark(session) if mark else None

    fresh: list[float] = []
    fresh_marks: set[Hashable] = set()
    for _ in range(fresh_sessions):
        with open_session() as session:
            seconds, seen = timed(session)
        fresh.append(seconds)
        fresh_marks.add(seen)
    with open_session() as session:
        aged = [timed(session) for _ in range(repetitions)]
    times = tuple(seconds for seconds, _ in aged)
    marked = next((at for at, (_, seen) in enumerate(aged, 1) if seen not in fresh_marks), None)
    changed = change_point(statistics.median(fresh), times, ratio=ratio, window=window)
    return AgedReport(tuple(fresh), times, changed, marked)
