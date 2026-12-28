"""Fetch pages of many hosts with one second between two requests to the same host."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.host_spacing import baseline, optimized

GAP = 1.0


@dataclass(frozen=True)
class Outcome:
    fetched: list[int]
    seconds: float
    shortest_gap: float


Spacing = baseline.GlobalSpacing | optimized.PerKeySpacing


def _fetch(make: Callable[[], Spacing]) -> Callable[[list[str]], Outcome]:
    async def work(hosts: list[str]) -> Outcome:
        spacing, now = make(), asyncio.get_running_loop().time
        started = now()
        visits: dict[str, list[float]] = {}

        async def fetch(number: int, host: str) -> int:
            await spacing.wait(host)
            visits.setdefault(host, []).append(now())
            await asyncio.sleep(0.2)
            return number

        fetched = await asyncio.gather(*(fetch(n, host) for n, host in enumerate(hosts)))
        gaps = [b - a for times in visits.values() for a, b in pairwise(times)]
        return Outcome(fetched, now() - started, min(gaps))

    return lambda hosts: run_virtual(work(hosts))


def _requests(count: int, hosts: int) -> list[str]:
    pick = random.Random(count)
    return [f"host-{pick.randrange(hosts)}" for _ in range(count)]


def polite(expected: Outcome, result: Outcome) -> bool:
    """The same pages, and no host was asked too early."""
    return expected.fetched == result.fetched and result.shortest_gap >= GAP - 1e-6


SUITE = Suite(
    technique="concurrency.host_spacing",
    variants=(
        Variant("one global pause", _fetch(lambda: baseline.GlobalSpacing(GAP))),
        Variant(
            "a pause per host",
            _fetch(
                lambda: optimized.PerKeySpacing(GAP, clock=asyncio.get_running_loop().time),
            ),
        ),
    ),
    datasets={
        "small": lambda: _requests(200, 20),
        "medium": lambda: _requests(1000, 100),
        "large": lambda: _requests(2500, 200),
    },
    equivalent=polite,
    observe=lambda outcome: {
        "simulated_s": outcome.seconds,
        "shortest_gap_s": outcome.shortest_gap,
    },
    time_is_secondary=True,
    notes="the seconds are simulated; no host may be asked twice within one of them",
)
