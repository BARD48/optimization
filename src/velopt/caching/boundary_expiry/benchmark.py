"""Shops in several time zones are asked all day long whether they are open."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta, timezone
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.boundary_expiry.baseline import LifetimeCache
from velopt.caching.boundary_expiry.optimized import BoundaryCache, Ends

START = datetime(2030, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Shop:
    zone: timezone
    opens: time
    closes: time

    def changes(self, now: datetime) -> list[datetime]:
        """Today's and tomorrow's opening and closing, in the shop's own zone."""
        today = now.astimezone(self.zone).date()
        return [
            datetime.combine(today + timedelta(days=day), hour, self.zone)
            for day in (0, 1)
            for hour in (self.opens, self.closes)
        ]

    def answer(self, now: datetime) -> str:
        return "open" if self.opens <= now.astimezone(self.zone).time() < self.closes else "closed"


@dataclass(frozen=True)
class Day:
    shops: list[Shop]
    #: Seconds after START, and which shop.
    questions: list[tuple[float, int]]


@dataclass(frozen=True)
class Outcome:
    answers: list[str]
    right: list[bool]
    computed: int


def make_day(questions: int, shops: int = 40, seed: int = 1) -> Day:
    pick = random.Random(seed)
    made = [
        Shop(
            timezone(timedelta(minutes=15 * pick.randint(-40, 40))),
            time(pick.randint(6, 10), pick.choice((0, 15, 30))),
            time(pick.randint(16, 22), pick.choice((0, 15, 30))),
        )
        for _ in range(shops)
    ]
    asked = sorted((pick.uniform(0, 86_400), pick.randrange(shops)) for _ in range(questions))
    return Day(made, asked)


def _through(make: Callable[[Callable[[], datetime]], Any]) -> Callable[[Day], Outcome]:
    def run(day: Day) -> Outcome:
        now, computed = START, 0
        cache = make(lambda: now)
        answers, right = [], []
        for second, number in day.questions:
            now = START + timedelta(seconds=second)
            shop = day.shops[number]

            def compute(ends: Ends, shop: Shop = shop, now: datetime = now) -> str:
                nonlocal computed
                computed += 1
                for change in shop.changes(now):
                    ends.at(change)
                return shop.answer(now)

            answers.append(cache.get(number, compute))
            right.append(answers[-1] == shop.answer(now))
        return Outcome(answers, right, computed)

    return run


def agree(expected: Outcome, result: Outcome) -> bool:
    """Every answer that both gave in time is the same one."""
    return len(expected.answers) == len(result.answers) and all(
        a == b or not (right_a and right_b)
        for a, b, right_a, right_b in zip(
            expected.answers, result.answers, expected.right, result.right, strict=True
        )
    )


def _lifetime(**time: float) -> Callable[[Callable[[], datetime]], Any]:
    return lambda clock: LifetimeCache(timedelta(**time), clock=clock)


SUITE = Suite(
    technique="caching.boundary_expiry",
    variants=(
        Variant("lifetime of 2 hours", _through(_lifetime(hours=2))),
        Variant("lifetime of 5 minutes", _through(_lifetime(minutes=5))),
        Variant(
            "2 hours or the next boundary",
            _through(lambda clock: BoundaryCache(timedelta(hours=2), clock=clock)),
        ),
    ),
    datasets={
        "small": lambda: make_day(2_000),
        "medium": lambda: make_day(20_000),
        "large": lambda: make_day(100_000),
    },
    equivalent=agree,
    observe=lambda outcome: {
        "wrong_answers": outcome.right.count(False),
        "computed": outcome.computed,
    },
    time_is_secondary=True,
    notes="the time includes checking each answer; computing one is very cheap here",
)
