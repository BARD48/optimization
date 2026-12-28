"""Arms on a made-up service whose requests leave background work behind, in made-up time."""

from __future__ import annotations

import random
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.idle_between_arms.baseline import pause_between_arms
from velopt.measurement.idle_between_arms.optimized import wait_until_idle


class Service:
    """Works on one background job after the other whenever its clock moves."""

    def __init__(self) -> None:
        self.now = 0.0
        self.jobs: deque[list[float]] = deque()  # (owner, seconds left)
        self.arm = 0
        self.charged: dict[int, float] = {}  # work done while an arm was being measured
        self.caused: dict[int, float] = {}

    def request(self, cost: float) -> None:
        self.jobs.append([self.arm, cost])
        self.caused[self.arm] = self.caused.get(self.arm, 0.0) + cost
        self.sleep(0.01)

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        while self.jobs and seconds > 0:
            job = self.jobs[0]
            done = min(seconds, job[1])
            self.charged[self.arm] = self.charged.get(self.arm, 0.0) + done
            job[1] -= done
            seconds -= done
            if job[1] <= 1e-12:
                self.jobs.popleft()


@dataclass(frozen=True)
class Outcome:
    requests: int
    misplaced: float  #: share of the background work that was charged to another arm
    waited: float


def _arms(count: int, seed: int = 1) -> list[list[float]]:
    """Every second arm causes light work, the others heavy work."""
    pick = random.Random(seed)
    return [
        [pick.uniform(0, 0.04 if arm % 2 else 0.012) for _ in range(40)] for arm in range(count)
    ]


def _run(settle: Callable[[Service], float]) -> Callable[[list[list[float]]], Outcome]:
    def run(arms: list[list[float]]) -> Outcome:
        service, waited = Service(), 0.0
        for number, costs in enumerate(arms):
            service.arm = number
            for cost in costs:
                service.request(cost)
            waited += settle(service)
        caused = sum(service.caused.values())
        right = sum(min(service.charged.get(a, 0.0), service.caused[a]) for a in service.caused)
        return Outcome(sum(map(len, arms)), 1 - right / caused, waited)

    return run


def _idle(service: Service) -> float:
    return wait_until_idle(
        {"jobs": lambda: len(service.jobs)},
        interval=0.02,
        clock=lambda: service.now,
        sleep=service.sleep,
    )


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {
        "work_in_wrong_arm_pct": round(100 * outcome.misplaced, 1),
        "made_up_seconds_waited": round(outcome.waited, 1),
    }


SUITE = Suite(
    technique="measurement.idle_between_arms",
    variants=(
        Variant("fixed pause", _run(lambda s: pause_between_arms(0.1, sleep=s.sleep))),
        Variant("wait until idle", _run(_idle)),
    ),
    datasets={
        "small": lambda: _arms(20),
        "medium": lambda: _arms(200),
        "large": lambda: _arms(2_000),
    },
    equivalent=lambda a, b: a.requests == b.requests,
    observe=_facts,
    time_is_secondary=True,
    notes="background work done after the next arm began is counted there",
)
