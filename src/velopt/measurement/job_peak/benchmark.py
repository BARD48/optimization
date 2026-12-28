"""Process maximum against a mark per job, in a simulated process whose true peaks are known."""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.job_peak import baseline, optimized

MIB = 1 << 20
IDLE = 40 * MIB


class SimulatedProcess:
    """Resident memory and a high-water mark, as a system keeps them."""

    def __init__(self, *, can_reset: bool = True) -> None:
        self.resident = self.highest = IDLE
        self._can_reset = can_reset

    def reset(self) -> bool:
        if self._can_reset:
            self.highest = self.resident
        return self._can_reset

    def read(self) -> tuple[int | None, int | None]:
        return self.resident, self.highest

    def run(self, levels: Sequence[int]) -> None:
        """A job that holds these amounts one after the other and then frees everything."""
        for level in levels:
            self.resident = IDLE + level
            self.highest = max(self.highest, self.resident)
        self.resident = IDLE


@dataclass(frozen=True)
class Peaks:
    reported: tuple[int | None, ...]
    truth: tuple[int, ...]


def _jobs(count: int) -> list[list[int]]:
    """Mostly small jobs and now and then a large one."""
    pick = random.Random(count)
    return [
        [pick.randrange(1, 900 if pick.random() < 0.05 else 60) * MIB for _ in range(20)]
        for _ in range(count)
    ]


def _process_maximum(jobs: list[list[int]]) -> Peaks:
    process, reported = SimulatedProcess(), []
    for job in jobs:
        with baseline.JobPeak(lambda: process.highest) as measured:
            process.run(job)
        reported.append(measured.peak)
    return Peaks(tuple(reported), tuple(IDLE + max(job) for job in jobs))


def _mark_per_job(jobs: list[list[int]], can_reset: bool = True) -> Peaks:
    process, reported = SimulatedProcess(can_reset=can_reset), []
    for job in jobs:
        with optimized.JobPeak(process) as measured:
            process.run(job)
        reported.append(measured.peak)
    return Peaks(tuple(reported), tuple(IDLE + max(job) for job in jobs))


def right_for_records(expected: Peaks, result: Peaks) -> bool:
    """For a job that is larger than all before it, every variant must give the true peak."""
    highest = IDLE
    for truth, first, second in zip(
        expected.truth, expected.reported, result.reported, strict=True
    ):
        if truth > highest and not first == second == truth:
            return False
        highest = max(highest, truth)
    return expected.truth == result.truth


def _facts(peaks: Peaks) -> Mapping[str, float]:
    pairs = list(zip(peaks.reported, peaks.truth, strict=True))
    return {
        "wrong": sum(reported not in (None, truth) for reported, truth in pairs),
        "unknown": sum(reported is None for reported, _ in pairs),
        "of": len(pairs),
    }


SUITE = Suite(
    technique="measurement.job_peak",
    variants=(
        Variant("process maximum", _process_maximum),
        Variant("mark per job", _mark_per_job),
        Variant("no reset here", lambda jobs: _mark_per_job(jobs, can_reset=False)),
    ),
    datasets={
        "small": lambda: _jobs(200),
        "medium": lambda: _jobs(2_000),
        "large": lambda: _jobs(20_000),
    },
    equivalent=right_for_records,
    observe=_facts,
    time_is_secondary=True,
    notes="wrong: jobs whose reported peak is not theirs; the process and its memory are simulated",
)
