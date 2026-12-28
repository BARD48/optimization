"""Pages that change every few hours, every few weeks or never, visited in simulated time.

An hour is the unit of time. A visit costs a request; a change that is not yet seen leaves the
stored copy out of date.
"""

from __future__ import annotations

import heapq
import random
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.io.revisit_interval.baseline import FixedPlanner
from velopt.io.revisit_interval.optimized import RevisitPlanner

DAYS = 60


@dataclass(frozen=True)
class Page:
    key: str
    changes: list[float]


@dataclass(frozen=True)
class Outcome:
    #: The version of each page that is stored after a last visit to all of them.
    versions: dict[str, int]
    visits: int
    most_in_one_hour: int
    mean_staleness: float


def _pages(count: int) -> list[Page]:
    pick = random.Random(count)
    pages = []
    for number in range(count):
        every = pick.choice([12.0, 24 * 20.0, None, None, None])
        changes, at = [], 0.0
        while every and at < DAYS * 24:
            at += pick.expovariate(1 / every)
            changes.append(at)
        pages.append(Page(f"page-{number}", changes))
    return pages


def simulate(pages: list[Page], planner: FixedPlanner | RevisitPlanner) -> Outcome:
    """Visit whatever is due for the whole time, then every page once more."""
    end = DAYS * 24.0
    by_key = {page.key: page for page in pages}
    stored = dict.fromkeys(by_key, 0)
    per_hour: dict[int, int] = {}
    stale = 0.0
    waiting = [(v.due, v.key, v) for v in (planner.first(p.key, 0.0, 24.0) for p in pages)]
    heapq.heapify(waiting)
    visits = 0
    while waiting:
        due, key, visit = heapq.heappop(waiting)
        now = min(due, end)
        changes, had = by_key[key].changes, stored[key]
        has = bisect_right(changes, now)
        if has > had:
            stale += now - changes[had]  # out of date since the first change it had missed
            stored[key] = has
        if due < end:
            visits += 1
            per_hour[int(now)] = per_hour.get(int(now), 0) + 1
            following = planner.after(visit, now, has > had)
            heapq.heappush(waiting, (following.due, key, following))
    return Outcome(stored, visits, max(per_hour.values()), stale / (len(pages) * end))


def _with(planner: FixedPlanner | RevisitPlanner) -> Callable[[list[Page]], Outcome]:
    return lambda pages: simulate(pages, planner)


SUITE = Suite(
    technique="io.revisit_interval",
    variants=(
        Variant("every 24 h", _with(FixedPlanner(24.0))),
        Variant("4 h to 14 days", _with(RevisitPlanner(shortest=4.0, longest=14 * 24.0))),
    ),
    datasets={
        "small": lambda: _pages(50),
        "medium": lambda: _pages(500),
        "large": lambda: _pages(1_500),
    },
    equivalent=lambda expected, result: expected.versions == result.versions,
    observe=lambda result: {
        "visits": result.visits,
        "most_in_one_hour": result.most_in_one_hour,
        "stale_share": round(result.mean_staleness, 4),
    },
    time_is_secondary=True,
    notes="simulated time; stale_share is the part of the time in which a stored page was out of"
    " date",
)
