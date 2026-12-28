"""Short, long and hanging jobs in simulated time: who is stopped, and how soon."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field

from velopt.bench import Suite, Variant
from velopt.reliability.progress_heartbeat.baseline import FixedTimeout
from velopt.reliability.progress_heartbeat.optimized import JobPulse, JobState, Pulse, PulseWatch

LOOK_EVERY = 10  # seconds between two looks of the watcher


@dataclass(frozen=True)
class Job:
    name: str
    seconds: int
    hangs_at: int | None = None


@dataclass
class Outcome:
    finished: set[str] = field(default_factory=set)
    living_stopped: int = 0
    noticed_after: list[int] = field(default_factory=list)


def make(count: int) -> list[Job]:
    """Seven of ten jobs are short, two take long, one hangs."""
    rng = random.Random(31)
    jobs = []
    for number in range(count):
        if number % 10 < 7:
            jobs.append(Job(f"short-{number}", rng.randint(20, 200)))
        elif number % 10 < 9:
            jobs.append(Job(f"long-{number}", rng.randint(900, 1500)))
        else:
            jobs.append(Job(f"hanging-{number}", 300, hangs_at=rng.randint(20, 200)))
    return jobs


def _stop(job: Job, second: int, outcome: Outcome) -> None:
    if job.hangs_at is None:
        outcome.living_stopped += 1
    else:
        outcome.noticed_after.append(second - job.hangs_at)


def _run_with_timeout(job: Job, limit: int, outcome: Outcome) -> None:
    second = 0
    watch = FixedTimeout(limit, clock=lambda: second)
    watch.start(job.name)
    for second in range(1, 10_000):
        if job.hangs_at is None and second == job.seconds:
            watch.finish(job.name)
            outcome.finished.add(job.name)
            return
        if second % LOOK_EVERY == 0 and watch.is_dead(job.name):
            _stop(job, second, outcome)
            return


def _run_with_pulse(job: Job, outcome: Outcome) -> None:
    second = 0
    stored: list[Pulse] = []
    worker = JobPulse(stored.append, every=5, clock=lambda: second)
    watch = PulseWatch(stalled_after=30, slow_after=300, clock=lambda: second)
    watch.see(job.name, None)
    for second in range(1, 10_000):
        if job.hangs_at is None or second < job.hangs_at:
            worker.advance()
        if job.hangs_at is None and second == job.seconds:
            worker.finish()
            outcome.finished.add(job.name)
            return
        if second % LOOK_EVERY == 0:
            state = watch.see(job.name, stored[-1] if stored else None)
            if state is JobState.STALLED:
                _stop(job, second, outcome)
                return


def _with_timeout(limit: int) -> Callable[[list[Job]], Outcome]:
    def run(jobs: list[Job]) -> Outcome:
        outcome = Outcome()
        for job in jobs:
            _run_with_timeout(job, limit, outcome)
        return outcome

    return run


def with_pulse(jobs: list[Job]) -> Outcome:
    outcome = Outcome()
    for job in jobs:
        _run_with_pulse(job, outcome)
    return outcome


def _short(outcome: Outcome) -> set[str]:
    return {name for name in outcome.finished if name.startswith("short")}


SUITE = Suite(
    technique="reliability.progress_heartbeat",
    variants=(
        Variant("fixed timeout, short", _with_timeout(300)),
        Variant("fixed timeout, long", _with_timeout(1800)),
        Variant("pulse of the work", with_pulse),
    ),
    datasets={"small": lambda: make(10), "medium": lambda: make(100), "large": lambda: make(400)},
    equivalent=lambda a, b: _short(a) == _short(b) and len(a.noticed_after) == len(b.noticed_after),
    observe=lambda outcome: {
        "living_stopped": outcome.living_stopped,
        "hanging_noticed_after_s": max(outcome.noticed_after),
    },
    time_is_secondary=True,
    notes="simulated seconds; all must finish the short jobs and notice every one that hangs",
)
