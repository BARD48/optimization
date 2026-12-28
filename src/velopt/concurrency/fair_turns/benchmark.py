"""One tenant fills the queue, many others add a few items each. Who is served when?"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.fair_turns.baseline import FifoQueue
from velopt.concurrency.fair_turns.optimized import FairQueue

Item = tuple[int, int, int]  # tenant, flow, number; tenant 0 is the busy one


@dataclass(frozen=True)
class Outcome:
    served: list[Item]

    def worst_quiet(self) -> int:
        """The latest place at which a quiet tenant got its first answer."""
        first: dict[int, int] = {}
        for place, (tenant, _, _) in enumerate(self.served):
            first.setdefault(tenant, place)
        return max(place for tenant, place in first.items() if tenant)


def _items(count: int, tenants: int) -> list[Item]:
    pick = random.Random(count)
    busy = [(0, pick.randrange(5), number) for number in range(count)]
    quiet = [(pick.randrange(1, tenants), pick.randrange(2), n) for n in range(count // 10)]
    start = count // 2  # half of the bulk is there before anybody else comes
    rest = busy[start:] + quiet
    pick.shuffle(rest)
    return busy[:start] + rest


def _variant(make: Callable[[], Any]) -> Callable[[list[Item]], Outcome]:
    def run(items: list[Item]) -> Outcome:
        queue, served, half = make(), [], len(items) // 2
        for item in items[:half]:
            queue.push(item, item[0], item[1])
        for item in items[half:]:  # from here on, one is served for each that arrives
            queue.push(item, item[0], item[1])
            served.append(queue.pop())
        while len(queue):
            served.append(queue.pop())
        return Outcome(served)

    return run


def _same_items_and_order_in_each_flow(expected: Outcome, result: Outcome) -> bool:
    def by_flow(outcome: Outcome) -> dict[tuple[int, int], list[int]]:
        flows: dict[tuple[int, int], list[int]] = {}
        for tenant, flow, number in outcome.served:
            flows.setdefault((tenant, flow), []).append(number)
        return flows

    return by_flow(expected) == by_flow(result)


SUITE = Suite(
    technique="concurrency.fair_turns",
    variants=(
        Variant("first in, first out", _variant(FifoQueue)),
        Variant("fair turns", _variant(FairQueue)),
    ),
    datasets={
        "small": lambda: _items(5_000, 20),
        "medium": lambda: _items(50_000, 200),
        "large": lambda: _items(150_000, 500),
    },
    equivalent=_same_items_and_order_in_each_flow,
    observe=lambda outcome: {"worst_quiet": outcome.worst_quiet()},
    time_is_secondary=True,
    notes="worst_quiet is the latest place in the order at which a quiet tenant was first served",
)
