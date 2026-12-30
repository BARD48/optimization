"""Total time against the window, for simulated workers whose capacity is known."""

from __future__ import annotations

import heapq
import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.backlog_drain import baseline, optimized

STARTUP = 2.0  # seconds before the consumer takes its first job
WARMUP = 1.0  # extra seconds of each worker's first job


@dataclass(frozen=True)
class Run:
    workers: int
    truth: float  # jobs per second once warm
    completions: tuple[optimized.Completion, ...]


def simulate(workers: int, lengths: list[float], *, seed: int = 0) -> Run:
    """Workers take the jobs in a random order, on a clock that is only a number."""
    order = list(lengths)
    random.Random(seed).shuffle(order)
    free = [(STARTUP, worker, True) for worker in range(workers)]
    done = []
    for number, length in enumerate(order):
        at, worker, cold = heapq.heappop(free)
        end = at + length + (WARMUP if cold else 0.0)
        done.append(optimized.Completion(number, end))
        heapq.heappush(free, (end, worker, False))
    done.sort(key=lambda c: c.at)
    return Run(workers, workers * len(lengths) / sum(lengths), tuple(done))


def make_run(workers: int, jobs: int, *, long_every: int) -> Run:
    """Jobs of about a tenth of a second; with ``long_every``, some take forty times as long."""
    draw = random.Random(jobs)
    lengths = [
        (4.0 if long_every and n % long_every == 0 else 0.1) * draw.uniform(0.8, 1.2)
        for n in range(jobs)
    ]
    return simulate(workers, lengths)


@dataclass(frozen=True)
class Estimate:
    jobs: int
    rate: float
    truth: float


def _total(run: Run) -> Estimate:
    rate = baseline.total_rate([c.at for c in run.completions], 0.0)
    return Estimate(len(run.completions), rate, run.truth)


def _window(run: Run) -> Estimate:
    found = optimized.drain_rate(run.completions, workers=run.workers)
    return Estimate(found.done, found.rate, run.truth)


def _facts(estimate: Estimate) -> Mapping[str, float]:
    return {"error_pct": round(100 * abs(estimate.rate / estimate.truth - 1), 1)}


SUITE = Suite(
    technique="measurement.backlog_drain",
    variants=(Variant("jobs over total time", _total), Variant("window of the drain", _window)),
    datasets={
        "small": lambda: make_run(16, 320, long_every=0),
        "medium": lambda: make_run(32, 2000, long_every=50),
        "large": lambda: make_run(4, 40_000, long_every=0),
    },
    equivalent=lambda a, b: (a.jobs, a.truth) == (b.jobs, b.truth),
    observe=_facts,
    time_is_secondary=True,
    notes="error_pct: distance from the capacity of the simulated workers; in the very long run "
    "both are close and the simple division is enough",
)
