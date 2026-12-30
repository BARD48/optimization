"""One look at the clock against calibrated loops, on calls whose duration is known."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial

from velopt.bench import Suite, Variant
from velopt.measurement.cpu_and_wall import baseline, optimized


def spin(seconds: float) -> None:
    """Compute until ``seconds`` have passed."""
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        sum(range(10))


def wait(seconds: float) -> None:
    """Do nothing until ``seconds`` have passed; sleeping again if a system wakes early."""
    end = time.perf_counter() + seconds
    while (left := end - time.perf_counter()) > 0:
        time.sleep(left)


@dataclass(frozen=True)
class Known:
    """A call whose duration is known, and how long one sample of it should be."""

    kind: Callable[[float], None]
    seconds: float
    sample_seconds: float


@dataclass(frozen=True)
class Readings:
    truth: tuple[float, ...]
    wall: tuple[float, ...]
    #: Whether the reading said "computing" or "waiting"; ``None`` when it could not.
    computing: tuple[bool | None, ...]
    clock_step: float


def _one_look(cases: list[Known]) -> Readings:
    wall = tuple(baseline.measure(partial(case.kind, case.seconds)) for case in cases)
    step = time.get_clock_info("time").resolution
    return Readings(tuple(c.seconds for c in cases), wall, (None,) * len(cases), step)


def _loops(cases: list[Known]) -> Readings:
    timings = []
    for case in cases:
        call = lambda c=case: c.kind(c.seconds)  # noqa: E731
        loops = optimized.loops_for(call, case.sample_seconds)
        timings.append(optimized.measure(call, loops=loops, step=CLOCK_STEP))
    return Readings(
        tuple(case.seconds for case in cases),
        tuple(timing.wall for timing in timings),
        tuple(None if timing.busy is None else timing.busy > 0.5 for timing in timings),
        time.get_clock_info("perf_counter").resolution,
    )


def timed_the_same_calls(expected: Readings, result: Readings) -> bool:
    """Neither may claim less than the known duration, by more than one step of its own clock."""
    return expected.truth == result.truth and all(
        wall >= truth - 1.01 * readings.clock_step
        for readings in (expected, result)
        for wall, truth in zip(readings.wall, readings.truth, strict=True)
    )


def _facts(readings: Readings) -> Mapping[str, float]:
    errors = [
        abs(wall - truth) / truth for wall, truth in zip(readings.wall, readings.truth, strict=True)
    ]
    return {
        "worst_error_pct": round(100 * max(errors), 1),
        "kinds_told": sum(kind is not None for kind in readings.computing),
    }


CLOCK_STEP = optimized.cpu_clock_step()

SUITE = Suite(
    technique="measurement.cpu_and_wall",
    variants=(Variant("one look at the clock", _one_look), Variant("calibrated loops", _loops)),
    datasets={
        "small": lambda: [Known(spin, 0.0002, 0.01), Known(spin, 0.001, 0.01)],
        "medium": lambda: [Known(spin, 0.0002, 0.12), Known(spin, 0.005, 0.12)],
        "large": lambda: [Known(spin, 0.002, 0.12), Known(wait, 0.03, 0.4)],
    },
    equivalent=timed_the_same_calls,
    observe=_facts,
    time_is_secondary=True,
    notes="kinds_told: calls recognised as computing or waiting; loops buy accuracy with time",
)
