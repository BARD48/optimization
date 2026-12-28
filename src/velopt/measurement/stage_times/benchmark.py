"""One timer, summed parts and the stage clock on requests with overlapping downloads."""

from __future__ import annotations

import contextvars
import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.measurement.stage_times import baseline, optimized


@dataclass(frozen=True)
class Request:
    queue: float
    downloads: tuple[float, ...]
    compute: float
    gap: float


@dataclass(frozen=True)
class Breakdown:
    elapsed: float
    accounted: float
    truth: float


class HandClock:
    """The clock of a simulation: it moves when the script says so."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def requests(count: int, seed: int = 1) -> list[Request]:
    pick = random.Random(seed)
    return [
        Request(
            queue=pick.uniform(0, 5),
            downloads=tuple(pick.uniform(1, 9) for _ in range(pick.randint(2, 5))),
            compute=pick.uniform(1, 4),
            gap=pick.uniform(0, 1),
        )
        for _ in range(count)
    ]


def replay(work: list[Request], hand: HandClock, stage: Callable[..., Any]) -> None:
    """Go through every request. Each download has a context of its own, like a task."""
    for request in work:
        with stage("queue", waiting=True):
            hand.now += request.queue
        begin = hand.now
        with stage("load"):
            lanes = [
                (seconds, contextvars.copy_context(), stage("download", waiting=True))
                for seconds in request.downloads
            ]
            for _, context, span in lanes:
                context.run(span.__enter__)
            for seconds, context, span in sorted(lanes, key=lambda lane: lane[0]):
                hand.now = begin + seconds
                context.run(span.__exit__, None, None, None)
        with stage("compute"):
            hand.now += request.compute
        hand.now += request.gap


def _in_stages(work: list[Request]) -> float:
    """The time during which a request was in any stage at all."""
    return math.fsum(r.queue + max(r.downloads) + r.compute for r in work)


def _usual(kind: type[baseline.OneTimer]) -> Callable[[list[Request]], Breakdown]:
    def run(work: list[Request]) -> Breakdown:
        hand = HandClock()
        timer = kind(hand)
        replay(work, hand, timer.stage)
        return Breakdown(timer.elapsed(), math.fsum(timer.parts.values()), _in_stages(work))

    return run


def _stage_clock(work: list[Request]) -> Breakdown:
    hand = HandClock()
    clock = optimized.StageClock(clock=hand)
    replay(work, hand, clock.stage)
    report = clock.report()
    return Breakdown(report.elapsed, report.working + report.waiting, _in_stages(work))


def _facts(result: Breakdown) -> Mapping[str, float]:
    return {
        "accounted_pct": round(100 * result.accounted / result.elapsed, 1),
        "truth_pct": round(100 * result.truth / result.elapsed, 1),
    }


SUITE = Suite(
    technique="measurement.stage_times",
    variants=(
        Variant("one timer", _usual(baseline.OneTimer)),
        Variant("summed parts", _usual(baseline.SummedParts)),
        Variant("stage clock", _stage_clock),
    ),
    datasets={
        "small": lambda: requests(100),
        "medium": lambda: requests(1_000),
        "large": lambda: requests(4_000),
    },
    equivalent=lambda a, b: math.isclose(a.elapsed, b.elapsed, rel_tol=1e-9),
    observe=_facts,
    time_is_secondary=True,
    notes="accounted_pct: share of the time given to stages; above 100 it was counted twice",
)
