"""One worker; a bulk source offers far more than it serves, next to a little urgent work."""

from __future__ import annotations

import random
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.concurrency.backlog_cap import baseline, optimized

TTL = 30.0
#: for each tick the items offered
Traffic = list[list[str]]


@dataclass(frozen=True)
class Outcome:
    calm: list[str]
    accepted: int
    served: int
    urgent_served: int
    most_waiting: int


def _traffic(ticks: int, bulk: float) -> Traffic:
    pick = random.Random(ticks)
    traffic = []
    for tick in range(ticks):
        offered = [f"bulk-{tick}-{n}" for n in range(3) if pick.random() < bulk / 3]
        if tick % 4 == 0:
            offered.append(f"urgent-{tick}")
        traffic.append(offered)
    return traffic


def _serve(queue: object, traffic: Traffic, now: list[float]) -> tuple[list[str], int, int]:
    served: list[str] = []
    accepted = most = 0
    for tick, offered in enumerate(traffic):
        now[0] = float(tick)
        for item in offered:
            offer = queue.offer(item.split("-")[0], item, ttl=TTL)  # type: ignore[attr-defined]
            accepted += offer.accepted
        most = max(most, queue.waiting())  # type: ignore[attr-defined]
        found = queue.take()  # type: ignore[attr-defined]
        if found:
            served.append(found.payload)
    return served, accepted, most


def _outcome(calm: list[str], result: tuple[list[str], int, int]) -> Outcome:
    served, accepted, most = result
    urgent = sum(item.startswith("urgent") for item in served)
    return Outcome(calm, accepted, len(served), urgent, most)


def _open(both: tuple[Traffic, Traffic]) -> Outcome:
    now = [0.0]
    calm = _serve(baseline.OpenQueue(clock=lambda: now[0]), both[0], now)[0]
    return _outcome(calm, _serve(baseline.OpenQueue(clock=lambda: now[0]), both[1], now))


def _capped(both: tuple[Traffic, Traffic]) -> Outcome:
    now = [0.0]
    results = []
    with tempfile.TemporaryDirectory() as folder:
        for number, traffic in enumerate(both):
            queue = optimized.BacklogCap(
                Path(folder) / f"{number}.db",
                per_class={"bulk": 10, "urgent": 10},
                total=15,
                clock=lambda: now[0],
            )
            results.append(_serve(queue, traffic, now))
            queue.close()
    return _outcome(results[0][0], results[1])


def _data(ticks: int) -> Callable[[], tuple[Traffic, Traffic]]:
    return lambda: (_traffic(ticks // 4, 0.3), _traffic(ticks, 2.0))


SUITE = Suite(
    technique="concurrency.backlog_cap",
    variants=(Variant("no cap on waiting", _open), Variant("capped at the door", _capped)),
    datasets={"small": _data(60), "medium": _data(300), "large": _data(1000)},
    equivalent=lambda expected, result: (
        expected.calm == result.calm and result.urgent_served >= expected.urgent_served
    ),
    observe=lambda outcome: {
        "expired_share": 1 - outcome.served / outcome.accepted,
        "urgent_served": outcome.urgent_served,
        "most_waiting": outcome.most_waiting,
    },
    time_is_secondary=True,
    notes="ticks are simulated; the capped queue is on disk, the open one in memory",
)
