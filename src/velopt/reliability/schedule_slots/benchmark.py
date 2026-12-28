"""Three processes that all want to run the same jobs, simulated with one clock."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.schedule_slots.baseline import SleepLoop
from velopt.reliability.schedule_slots.optimized import SlotClaim, SlotClaimer, slot_at

# Seconds. With more than four slots, the drifting loops would leave one out altogether.
PERIOD, POLL, WORK = 3600, 900, 90
Claimer = SleepLoop | SlotClaimer


@dataclass(frozen=True)
class Plan:
    jobs: int
    slots: int


@dataclass(frozen=True)
class Runs:
    #: (job, time of its start) for every run
    starts: list[tuple[str, float]]

    @property
    def covered(self) -> set[tuple[str, int]]:
        return {(job, slot_at(start, PERIOD)) for job, start in self.starts}


def _simulate(
    claimers: Callable[[Path, Callable[[], float]], list[Claimer]],
) -> Callable[..., Runs]:
    def run(plan: Plan) -> Runs:
        now = 0.0
        starts: list[tuple[str, float]] = []
        with tempfile.TemporaryDirectory() as folder:
            processes = claimers(Path(folder) / "slots.db", lambda: now)
            for step in range(plan.slots * PERIOD // POLL):
                begun: list[tuple[Claimer, SlotClaim]] = []
                now = float(step * POLL)
                for process in processes:
                    for number in range(plan.jobs):
                        claim = process.claim(f"job {number}", PERIOD)
                        if claim:
                            starts.append((claim.job, now))
                            begun.append((process, claim))
                now += WORK
                for process, claim in begun:
                    process.finish(claim)
        return Runs(starts)

    return run


def _loops(path: Path, clock: Callable[[], float]) -> list[Claimer]:
    return [SleepLoop(clock) for _ in range(3)]


def _slots(path: Path, clock: Callable[[], float]) -> list[Claimer]:
    return [SlotClaimer(path, clock=clock) for _ in range(3)]


SUITE = Suite(
    technique="reliability.schedule_slots",
    variants=(
        Variant("sleep for the interval", _simulate(_loops)),
        Variant("claim a slot", _simulate(_slots)),
    ),
    datasets={
        "small": lambda: Plan(1, 2),
        "medium": lambda: Plan(2, 4),
        "large": lambda: Plan(3, 4),
    },
    equivalent=lambda a, b: a.covered == b.covered,
    observe=lambda runs: {
        "runs": len(runs.starts),
        "slots": len(runs.covered),
        "latest_start_s": max(start - slot_at(start, PERIOD) for _, start in runs.starts),
    },
    time_is_secondary=True,
    notes="both must cover every slot; the time is that of the bookkeeping, no work is done",
)
