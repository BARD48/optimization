"""Pages that are read at one hour of each day, some that are always read, and some only once."""

from __future__ import annotations

import random
from collections.abc import Callable
from hashlib import blake2b
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.caching.seasonal_retention.baseline import ranked_by_decay
from velopt.caching.seasonal_retention.optimized import SeasonalCounts

HOURS = 24
HALF_LIFE = 2.0  # hours


class Trace(NamedTuple):
    requests: list[tuple[float, str]]  # hours since the start, page
    room: int


class Outcome(NamedTuple):
    answers: list[str]
    hits: int


def make(days: int, pages: int) -> Trace:
    """Each hour has pages of its own. There is room for half of all pages that return."""
    pick = random.Random(days * pages)
    requests = []
    for hour in range(days * HOURS):
        names = [f"hour {hour % HOURS} page {n}" for n in range(pages)]
        names += [f"always {pick.randrange(pages)}" for _ in range(pages)]
        names += [f"once {hour} {n}" for n in range(pages // 2)]
        pick.shuffle(names)
        requests += [(hour + at / len(names), name) for at, name in enumerate(names)]
    return Trace(requests, HOURS * pages // 2)


def _run(
    trace: Trace,
    used: Callable[[str, float], None],
    ranked: Callable[[dict[str, float], float], list[str]],
) -> Outcome:
    """A store that is tidied up once an hour."""
    store: dict[str, str] = {}
    last_used: dict[str, float] = {}
    answers, hits, hour = [], 0, 0
    for now, page in trace.requests:
        if int(now) != hour:
            hour = int(now)
            for name in ranked(last_used, now)[trace.room :]:
                del store[name], last_used[name]
        used(page, now)
        last_used[page] = now
        if page in store:
            hits += 1
        else:
            store[page] = blake2b(page.encode(), digest_size=8).hexdigest()
        answers.append(store[page])
    return Outcome(answers, hits)


def _decay(trace: Trace) -> Outcome:
    return _run(
        trace,
        lambda page, now: None,
        lambda last_used, now: ranked_by_decay(last_used, now, HALF_LIFE),
    )


def _season(trace: Trace) -> Outcome:
    time = 0.0
    counts: SeasonalCounts[str] = SeasonalCounts(
        HOURS, lambda now: int(now) % HOURS, max_items=5_000, clock=lambda: time
    )

    def used(page: str, now: float) -> None:
        nonlocal time
        time = now
        counts.used(page)

    def ranked(last_used: dict[str, float], now: float) -> list[str]:
        nonlocal time
        time = now
        return counts.ranked(last_used, HALF_LIFE)

    return _run(trace, used, ranked)


SUITE = Suite(
    technique="caching.seasonal_retention",
    variants=(Variant("decay", _decay), Variant("decay and season", _season)),
    datasets={
        "small": lambda: make(4, 6),
        "medium": lambda: make(10, 10),
        "large": lambda: make(20, 15),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "hits": outcome.hits,
        "share_of_hits": round(outcome.hits / len(outcome.answers), 3),
    },
    time_is_secondary=True,
    notes="making a page costs next to nothing here; look at the hits, not at the time",
)
