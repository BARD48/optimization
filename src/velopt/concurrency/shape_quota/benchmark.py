"""Exploring a site with real pages and endless filters, with and without shape quotas."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.concurrency.shape_quota import baseline, optimized


@dataclass(frozen=True)
class Outcome:
    tidy: frozenset[str]
    articles: int
    filtered: int


def _links(address: str, articles: int, trap: bool) -> list[str]:
    """The start page lists a filter and the first article. Each filtered view links to two."""
    if address == "/":
        return (["/filter?set=1"] if trap else []) + ["/articles/1"]
    number = int(address.rsplit("=" if address.startswith("/filter") else "/", 1)[1])
    if address.startswith("/filter"):
        return [f"/filter?set={2 * number}", f"/filter?set={2 * number + 1}"]
    return [f"/articles/{number + 1}"] if number < articles else []


def _explore(site: tuple[int, int, bool], gate: object) -> list[str]:
    articles, _, trap = site
    queue: deque[str] = deque(["/"])
    seen = {"/"}
    visited: list[str] = []
    while queue:
        address = queue.popleft()
        if not gate.admit(address).allowed:  # type: ignore[attr-defined]
            continue
        visited.append(address)
        for link in _links(address, articles, trap):
            if link not in seen:
                seen.add(link)
                queue.append(link)
    return visited


def _run(make: Callable[[int], object]) -> Callable[[tuple[int, int, bool]], Outcome]:
    def run(site: tuple[int, int, bool]) -> Outcome:
        articles, budget, _ = site
        tidy = _explore((articles, budget, False), make(budget))
        found = _explore(site, make(budget))
        return Outcome(
            frozenset(tidy),
            sum(address.startswith("/articles/") for address in found),
            sum(address.startswith("/filter") for address in found),
        )

    return run


SUITE = Suite(
    technique="concurrency.shape_quota",
    variants=(
        Variant("one total budget", _run(baseline.TotalBudget)),
        Variant(
            "a share per shape",
            _run(lambda total: optimized.ShapeQuota(total // 2, total=total)),
        ),
    ),
    datasets={
        "small": lambda: (60, 122, True),
        "medium": lambda: (400, 802, True),
        "large": lambda: (2000, 4002, True),
    },
    equivalent=lambda expected, result: (
        expected.tidy == result.tidy and result.articles >= expected.articles
    ),
    observe=lambda outcome: {"articles": outcome.articles, "filter_pages": outcome.filtered},
    time_is_secondary=True,
    notes="pages of each kind reached within the same budget",
)
