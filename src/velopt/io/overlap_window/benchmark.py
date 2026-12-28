"""A growing source whose rows become visible later than their time says, polled many times."""

from __future__ import annotations

import random
from bisect import bisect_left, insort
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.io.overlap_window import baseline, optimized

OVERLAP = 5.0
Row = tuple[float, int]


@dataclass(frozen=True)
class Feed:
    """For each poll the rows ``(time, id)`` that became visible since the one before."""

    arrivals: Sequence[Sequence[Row]]

    @property
    def rows(self) -> int:
        return sum(map(len, self.arrivals))


@dataclass(frozen=True)
class Outcome:
    handled: list[tuple[int, float]]
    in_source: int
    rows_read: int
    ids_kept: int


def make_feed(polls: int, rows_each: int) -> Feed:
    """One row in ten is late, by less than the overlap. The last two polls bring nothing new."""
    pick = random.Random(polls)
    arrivals: list[list[Row]] = [[] for _ in range(polls + 6)]
    for number in range(polls * rows_each):
        time = number / rows_each
        late = pick.uniform(0, OVERLAP - 1) if pick.random() < 0.1 else 0.0
        arrivals[int(time + late)].append((time, number))
    return Feed(arrivals)


class _Source:
    """An index on time over the rows visible so far. Counts what it is asked to read."""

    def __init__(self) -> None:
        self.visible: list[Row] = []
        self.read = 0

    def fetch(self, since: float | None) -> list[tuple[int, float]]:
        first = 0 if since is None else bisect_left(self.visible, (since, -1))
        found = [(number, time) for time, number in self.visible[first:]]
        self.read += len(found)
        return found


def _poll_all(
    feed: Feed, poll: Callable[[_Source, list[tuple[int, float]]], None], kept: Callable[[], int]
) -> Outcome:
    source = _Source()
    handled: list[tuple[int, float]] = []
    for rows in feed.arrivals:
        for row in rows:
            insort(source.visible, row)
        poll(source, handled)
    return Outcome(handled, feed.rows, source.read, kept())


def _last_time(feed: Feed) -> Outcome:
    cursor = baseline.LastTimeCursor()
    return _poll_all(
        feed,
        lambda source, handled: cursor.poll(source.fetch, lambda k, t: handled.append((k, t))),  # type: ignore[arg-type]
        lambda: 0,
    )


def _everything(feed: Feed) -> Outcome:
    cursor = baseline.RememberEverything()
    return _poll_all(
        feed,
        lambda source, handled: cursor.poll(source.fetch, lambda k, t: handled.append((k, t))),  # type: ignore[arg-type]
        lambda: len(cursor.handled),
    )


def _overlap(feed: Feed) -> Outcome:
    cursor = optimized.OverlapCursor(OVERLAP)

    def poll(source: _Source, handled: list[tuple[int, float]]) -> None:
        with cursor.window() as window:
            for key, time in source.fetch(window.since):
                if window.claim(key, time):
                    handled.append((key, time))
                    window.done(key, time)

    return _poll_all(feed, poll, lambda: len(cursor))


def nothing_twice_nothing_less(expected: Outcome, result: Outcome) -> bool:
    """The reference may miss rows. A variant may not repeat one or miss one the reference had."""
    once = len(set(result.handled)) == len(result.handled)
    return once and set(expected.handled) <= set(result.handled)


SUITE = Suite(
    technique="io.overlap_window",
    variants=(
        Variant("since the last time", _last_time),
        Variant("read all, keep all ids", _everything),
        Variant("overlap window", _overlap),
    ),
    datasets={
        "small": lambda: make_feed(20, 20),
        "medium": lambda: make_feed(60, 100),
        "large": lambda: make_feed(100, 120),
    },
    equivalent=nothing_twice_nothing_less,
    observe=lambda result: {
        "missed": result.in_source - len(result.handled),
        "rows_read": result.rows_read,
        "ids_kept": result.ids_kept,
    },
    time_is_secondary=True,
    notes="the first variant is fast because it does less: look at missed",
)
