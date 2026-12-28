"""Is the planned limit safe? Made-up workers with a known longest silence, in made-up time."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from velopt.bench import Suite, Variant
from velopt.measurement.tightened_limit_probe.baseline import longest_seen, looks_safe
from velopt.measurement.tightened_limit_probe.optimized import margin_probe

PLANNED, FACTOR = 60.0, 10.0


@dataclass
class Worker:
    """Gives a sign of life after each of its gaps. ``connected``: whether a limit is obeyed."""

    gaps: list[float]
    connected: bool = True
    now: float = 0.0
    _ends: list[float] = field(default_factory=list)
    _at: int = 0

    def clock(self) -> float:
        return self.now

    def __post_init__(self) -> None:
        total = 0.0
        for gap in self.gaps:
            total += gap
            self._ends.append(total)

    @property
    def safe(self) -> bool:
        return self.connected and max(self.gaps) <= PLANNED / FACTOR

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def age(self) -> float:
        """How long the present silence has lasted at this moment."""
        while self._at < len(self._ends) - 1 and self._ends[self._at] <= self.now:
            self._at += 1
        return max(0.0, self.now - (self._ends[self._at] - self.gaps[self._at]))

    def run(self, limit: float) -> int:
        self.now += self._ends[-1]
        return sum(gap > limit for gap in self.gaps) if self.connected else 0

    def violate(self, limit: float) -> int:
        self.now += 2 * limit
        return int(self.connected)


@dataclass(frozen=True)
class Verdicts:
    safe_called_safe: int
    unsafe_called_safe: int


def make_workers(count: int, gaps: int = 400, seed: int = 1) -> list[Worker]:
    """A third are safe, a third have one long silence, and a third do not obey the limit."""
    pick, workers = random.Random(seed), []
    for number in range(count):
        silences = [pick.uniform(0.1, 2.0) for _ in range(gaps)]
        if number % 3 == 1:
            silences[pick.randrange(gaps)] = pick.uniform(10, 40)
        workers.append(Worker(silences, connected=number % 3 != 2))
    return workers


def _sampled(worker: Worker) -> bool:
    every = sum(worker.gaps) / 20
    longest = longest_seen(worker.age, samples=19, every=every, sleep=worker.sleep)
    return looks_safe(longest, PLANNED, FACTOR)


def _probed(worker: Worker) -> bool:
    verdict = margin_probe(
        worker.run, worker.violate, planned=PLANNED, factor=FACTOR, clock=lambda: worker.now
    )
    return verdict.proven is True


def _all(judge: Callable[[Worker], bool]) -> Callable[[list[Worker]], Verdicts]:
    def run(workers: list[Worker]) -> Verdicts:
        called = []
        for worker in workers:
            fresh = Worker(worker.gaps, worker.connected)
            called.append((worker.safe, judge(fresh)))
        return Verdicts(called.count((True, True)), called.count((False, True)))

    return run


def _facts(verdicts: Verdicts) -> Mapping[str, float]:
    return {
        "unsafe_limits_called_safe": verdicts.unsafe_called_safe,
        "safe_limits_called_safe": verdicts.safe_called_safe,
    }


SUITE = Suite(
    technique="measurement.tightened_limit_probe",
    variants=(Variant("sampling", _all(_sampled)), Variant("tightened limit", _all(_probed))),
    datasets={
        "small": lambda: make_workers(30),
        "medium": lambda: make_workers(300),
        "large": lambda: make_workers(3_000),
    },
    equivalent=lambda a, b: a.safe_called_safe == b.safe_called_safe,
    observe=_facts,
    time_is_secondary=True,
    notes="two in three are unsafe: a rare long silence, or a limit that is not in force",
)
