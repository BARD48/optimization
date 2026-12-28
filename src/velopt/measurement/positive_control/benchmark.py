"""Searches through made-up logs for leaked secrets; some of the searches are broken."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.positive_control.baseline import search
from velopt.measurement.positive_control.optimized import ControlledProbe

LEAK = "secret="


@dataclass(frozen=True)
class Job:
    """One log to search. A broken search looks for a pattern that does not occur any more."""

    lines: list[str]
    broken: bool

    def find(self) -> list[str]:
        pattern = "SECRET:" if self.broken else LEAK
        return [line for line in self.lines if pattern in line]


@dataclass(frozen=True)
class Verdicts:
    of_working: tuple[bool | None, ...]
    falsely_clean: int


def make_jobs(count: int, lines: int = 60, seed: int = 1) -> list[Job]:
    pick, jobs = random.Random(seed), []
    for number in range(count):
        log = [f"request {pick.randrange(10**6)} served" for _ in range(lines)]
        if number % 2:
            log[pick.randrange(lines)] += f" {LEAK}{pick.randrange(10**9)}"
        jobs.append(Job(log, broken=number % 5 == 1))
    return jobs


def _plain(job: Job) -> bool | None:
    return search(job.find)[1]


def _controlled(job: Job) -> bool | None:
    def plant() -> str:
        job.lines.append(f"{LEAK}planted-7f3a")
        return job.lines[-1]

    probe = ControlledProbe(
        job.find,
        plant=plant,
        remove=job.lines.remove,
        is_planted=lambda line, planted: line == planted,
    )
    return probe.run().clean


def _all(judge: Callable[[Job], bool | None]) -> Callable[[list[Job]], Verdicts]:
    def run(jobs: list[Job]) -> Verdicts:
        said = [(job, judge(job)) for job in jobs]
        return Verdicts(
            tuple(clean for job, clean in said if not job.broken),
            sum(clean is True and any(LEAK in line for line in job.lines) for job, clean in said),
        )

    return run


def _facts(verdicts: Verdicts) -> Mapping[str, float]:
    return {
        "leaks_reported_as_clean": verdicts.falsely_clean,
        "searches_that_work": len(verdicts.of_working),
    }


SUITE = Suite(
    technique="measurement.positive_control",
    variants=(
        Variant("no findings = pass", _all(_plain)),
        Variant("with a planted case", _all(_controlled)),
    ),
    datasets={
        "small": lambda: make_jobs(200),
        "medium": lambda: make_jobs(4_000),
        "large": lambda: make_jobs(40_000),
    },
    equivalent=lambda a, b: a.of_working == b.of_working,
    observe=_facts,
    time_is_secondary=True,
    notes="where the search works both must agree; one in five searches is broken",
)
