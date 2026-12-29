"""Questions about periods of a daily count, against a store that keeps a part of the history."""

from __future__ import annotations

import random
from collections.abc import Callable
from datetime import date, timedelta
from functools import partial
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.reliability.stated_coverage.baseline import total_or_zero
from velopt.reliability.stated_coverage.optimized import Figure, Period, Source, measure

TODAY = date(2030, 1, 1)
KEPT = 90  # days that the store keeps


class Data(NamedTuple):
    counts: dict[date, int]
    questions: list[tuple[date, date, bool]]  # start, end, is the store on


class Shown(NamedTuple):
    value: int | None
    marked: bool  # the reader can see that it is not the whole figure
    truth: int


def _data(questions: int) -> Data:
    pick = random.Random(questions)
    counts = {TODAY - timedelta(days=back): pick.randrange(1, 20) for back in range(1, 400)}
    asked = []
    for _ in range(questions):
        length = pick.choice([1, 7, 30, 30, 90, 365])
        start = TODAY - timedelta(days=length)
        asked.append((start, TODAY, pick.random() < 0.9))
    return Data(counts, asked)


def _reader(counts: dict[date, int]) -> Callable[[date, date], int]:
    oldest = TODAY - timedelta(days=KEPT)

    def read(start: date, end: date) -> int:
        day, total = max(start, oldest), 0
        while day < end:
            total += counts.get(day, 0)
            day += timedelta(days=1)
        return total

    return read


def _truth(data: Data, start: date, end: date) -> int:
    return sum(count for day, count in data.counts.items() if start <= day < end)


def _plain(data: Data) -> list[Shown]:
    read = _reader(data.counts)
    return [
        Shown(total_or_zero(on, read, start, end), False, _truth(data, start, end))
        for start, end, on in data.questions
    ]


def _switched_off(on: bool) -> str | None:
    return None if on else "switched off"


def _stated(data: Data) -> list[Shown]:
    read = _reader(data.counts)
    shown = []
    for start, end, on in data.questions:
        store = Source(
            "store",
            read=lambda period: read(period.start, period.end),
            since=lambda: TODAY - timedelta(days=KEPT),
            unusable=partial(_switched_off, on),
        )
        answer = measure([store], Period(start, end), short="cut")
        value = answer.value if isinstance(answer, Figure) else None
        marked = not isinstance(answer, Figure) or not answer.complete
        shown.append(Shown(value, marked, _truth(data, start, end)))
    return shown


def agree_where_whole(expected: list[Shown], result: list[Shown]) -> bool:
    """Where the new answer claims the whole period, both show the same, true number."""
    return len(expected) == len(result) and all(
        new.marked or old.value == new.value == new.truth
        for old, new in zip(expected, result, strict=True)
    )


SUITE = Suite(
    technique="reliability.stated_coverage",
    variants=(Variant("zero or part", _plain), Variant("stated coverage", _stated)),
    datasets={
        "small": lambda: _data(20),
        "medium": lambda: _data(80),
        "large": lambda: _data(300),
    },
    equivalent=agree_where_whole,
    observe=lambda shown: {
        "wrong_without_saying": sum(not s.marked and s.value != s.truth for s in shown),
        "marked": sum(s.marked for s in shown),
    },
    time_is_secondary=True,
    notes="both read the same store; only one says which numbers are not the whole figure",
)
