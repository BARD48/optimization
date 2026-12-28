"""One worker empties a queue and is restarted every few jobs. How long does it stand still?"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.own_lease_recovery.baseline import LeaseQueue
from velopt.reliability.own_lease_recovery.optimized import OwnedJobs

LEASE = 600.0


@dataclass(frozen=True)
class Load:
    jobs: int
    killed_every: int

    def kills(self, value: int, killed: set[int]) -> bool:
        """Whether the worker dies with this job. Once per job, so that every job ends."""
        if value % self.killed_every or value in killed:
            return False
        killed.add(value)
        return True


@dataclass(frozen=True)
class Outcome:
    results: dict[int, int]
    waited: float  # seconds of the clock below, which moves only while the worker stands still


class _Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


def _token(load: Load) -> Outcome:
    clock = _Clock()
    results: dict[int, int] = {}
    queue = LeaseQueue(":memory:", lease=LEASE, clock=clock)
    try:
        for value in range(load.jobs):
            queue.put(value)
        killed: set[int] = set()
        while len(results) < load.jobs:
            loan = queue.take()
            if loan is None:
                clock.now += LEASE / 10  # everything left is lent to the worker's former lives
                continue
            number, value, token = loan
            if not load.kills(value, killed):
                queue.finish(number, token, value * 2)
                results[value] = value * 2
    finally:
        queue.close()
    return Outcome(results, clock.now - _Clock.now)


def _identity(load: Load) -> Outcome:
    clock = _Clock()
    results: dict[int, int] = {}
    with OwnedJobs(":memory:", lease=LEASE, clock=clock) as queue:
        for value in range(load.jobs):
            queue.put(value)
        worker, _ = queue.start("worker-0")
        killed: set[int] = set()
        while len(results) < load.jobs:
            job = queue.take(worker)
            if job is None:
                clock.now += LEASE / 10
                continue
            if load.kills(job.payload, killed):
                worker, _ = queue.start("worker-0")
            else:
                queue.finish(job, job.payload * 2)
                results[job.payload] = job.payload * 2
    return Outcome(results, clock.now - _Clock.now)


def _load(jobs: int) -> Callable[[], Load]:
    return lambda: Load(jobs, killed_every=10)


SUITE = Suite(
    technique="reliability.own_lease_recovery",
    variants=(Variant("wait for the lease", _token), Variant("own identity", _identity)),
    datasets={"small": _load(100), "medium": _load(1_000), "large": _load(3_000)},
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {"stood_still_s": outcome.waited},
    time_is_secondary=True,
    notes="stood_still_s is simulated waiting with a lease of 600 s; it is not part of the time",
)
