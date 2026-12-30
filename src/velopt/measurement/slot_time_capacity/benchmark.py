"""Made-up services, observed at low load and then saturated: who predicted the throughput?"""

from __future__ import annotations

import heapq
import math
import random
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.slot_time_capacity.baseline import capacity_from_latency
from velopt.measurement.slot_time_capacity.optimized import HeldSlots, capacity_from_slots

#: One request: (resource, seconds) in order; without a resource it is time spent elsewhere.
Steps = Sequence[tuple[str | None, float]]


def simulate(
    work: Sequence[Steps], slots: Mapping[str, int], clients: int
) -> tuple[float, list[float], list[HeldSlots]]:
    """Run ``clients`` who each send the next request when the last one is done, in made-up time.

    Returns the requests a second once the queues have formed, the latencies and what each request
    held.
    """
    free, queues = dict(slots), {name: deque[int]() for name in slots}
    records = [HeldSlots(0.0) for _ in work]
    step, latencies, ends = [0] * len(work), [], []
    events: list[tuple[float, int]] = []  # (moment, request whose step begins or ends)
    now, sent = 0.0, 0

    def begin(number: int) -> None:
        """Start the request's present step, or let it wait for a slot."""
        resource, seconds = work[number][step[number]]
        if resource is not None:
            if not free[resource]:
                queues[resource].append(number)
                return
            free[resource] -= 1
            records[number].held[resource] = records[number].held.get(resource, 0.0) + seconds
        heapq.heappush(events, (now + seconds, number))

    while sent < min(clients, len(work)):
        begin(sent)
        sent += 1
    while events:
        now, number = heapq.heappop(events)
        resource, _ = work[number][step[number]]
        step[number] += 1
        if resource is not None:
            free[resource] += 1
            if queues[resource]:
                begin(queues[resource].popleft())
        if step[number] < len(work[number]):
            begin(number)
            continue
        latencies.append(now - records[number].started)
        ends.append(now)
        if sent < len(work):
            records[sent].started = now
            begin(sent)
            sent += 1
    first, last = len(ends) // 5, len(ends) * 9 // 10  # neither the start nor the end
    return (last - first) / (ends[last] - ends[first]), latencies, records


@dataclass(frozen=True)
class Service:
    slots: dict[str, int]
    latencies: list[float]  #: at low load
    records: list[HeldSlots]
    true: float  #: requests a second when saturated
    simple: bool  #: one resource, and nothing happens without it


@dataclass(frozen=True)
class Outcome:
    simple: tuple[float, ...]
    errors: tuple[float, ...]


def make_services(count: int, requests: int = 300, seed: int = 1) -> list[Service]:
    pick, services = random.Random(seed), []
    for number in range(count):
        simple = number % 2 == 0
        slots = {"db": pick.randint(2, 10)} | ({} if simple else {"model": pick.randint(1, 4)})
        base, other = pick.uniform(0.01, 0.05), pick.uniform(0.05, 0.15)
        work: list[Steps] = []
        for _ in range(requests):
            steps: list[tuple[str | None, float]] = [("db", base * pick.uniform(0.5, 1.5))]
            if not simple:
                steps += [(None, other * pick.uniform(0.2, 1.8)), ("model", base * pick.random())]
            work.append(steps)
        true = simulate(work * 8, slots, clients=400)[0]
        _, latencies, records = simulate(work, slots, clients=1)
        services.append(Service(slots, latencies, records, true, simple))
    return services


def _all(predict: Callable[[Service], float]) -> Callable[[list[Service]], Outcome]:
    def run(services: list[Service]) -> Outcome:
        said = [(service, predict(service)) for service in services]
        return Outcome(
            tuple(value for service, value in said if service.simple),
            tuple(abs(value / s.true - 1) for s, value in said if not s.simple),
        )

    return run


def _slots(service: Service) -> float:
    return capacity_from_slots(service.records, service.slots).per_second or 0.0


def agree(expected: Outcome, result: Outcome) -> bool:
    return len(expected.simple) == len(result.simple) and all(
        math.isclose(a, b, rel_tol=1e-9)
        for a, b in zip(expected.simple, result.simple, strict=True)
    )


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {"mean_error_pct": round(100 * sum(outcome.errors) / len(outcome.errors), 1)}


SUITE = Suite(
    technique="measurement.slot_time_capacity",
    variants=(
        Variant(
            "from latency",
            _all(lambda s: capacity_from_latency(s.latencies, min(s.slots.values()))),
        ),
        Variant("from held slots", _all(_slots)),
    ),
    datasets={
        "small": lambda: make_services(20),
        "medium": lambda: make_services(50),
        "large": lambda: make_services(120),
    },
    equivalent=agree,
    observe=_facts,
    time_is_secondary=True,
    notes="services that do nothing outside of one slot must get the same prediction from both",
)
