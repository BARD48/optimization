"""Look for pages on a topic in a made-up web, with a budget of a tenth of its pages."""

from __future__ import annotations

import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.best_first_budget import baseline, optimized
from velopt.concurrency.best_first_budget.optimized import Explored


@dataclass(frozen=True)
class Web:
    links: list[list[int]]
    relevance: list[float]
    #: What can be told of a page before it is fetched: its relevance with errors.
    guess: list[float]


@dataclass(frozen=True)
class Outcome:
    #: Every page that can be reached, from a run with a budget that suffices.
    all_pages: list[int]
    relevant_found: int
    relevant_pages: int


def _web(count: int) -> Web:
    """Pages link mostly to pages with a similar relevance, as pages on a topic do."""
    pick = random.Random(count)
    relevance = [pick.random() ** 4 for _ in range(count)]
    ranked = sorted(range(count), key=relevance.__getitem__)
    place = {page: at for at, page in enumerate(ranked)}
    reach = max(2, count // 20)
    links = []
    for page in range(count):
        near = [
            ranked[min(count - 1, max(0, place[page] + pick.randint(-reach, reach)))]
            for _ in range(5)
        ]
        links.append([*near, *(pick.randrange(count) for _ in range(3))])
    return Web(links, relevance, [value + pick.gauss(0, 0.1) for value in relevance])


Search = Callable[..., Awaitable[Explored[int]]]


def _search(explore: Search) -> Callable[[Web], Outcome]:
    async def work(web: Web) -> Outcome:
        async def fetch(page: int) -> list[int]:
            return web.links[page]

        count = len(web.links)
        whole = await explore([0], fetch, web.guess.__getitem__, budget=count)
        short = await explore([0], fetch, web.guess.__getitem__, budget=count // 10)
        relevant = {page for page, value in enumerate(web.relevance) if value > 0.5}
        return Outcome(sorted(whole.visited), len(relevant & {*short.visited}), len(relevant))

    return lambda web: run_virtual(work(web))


SUITE = Suite(
    technique="concurrency.best_first_budget",
    variants=(
        Variant("breadth first", _search(baseline.explore)),
        Variant("best first", _search(optimized.explore)),
    ),
    datasets={
        "small": lambda: _web(1000),
        "medium": lambda: _web(10_000),
        "large": lambda: _web(30_000),
    },
    equivalent=lambda expected, result: expected.all_pages == result.all_pages,
    observe=lambda outcome: {
        "relevant_found": outcome.relevant_found,
        "of_relevant": outcome.relevant_pages,
    },
    time_is_secondary=True,
    notes="fetching costs nothing here, so the time is the bookkeeping; relevant_found is what "
    "a budget of a tenth of the pages brings",
)
