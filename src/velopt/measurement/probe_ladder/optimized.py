"""Time probes of which each adds one stage, and give each stage the difference.

A slow call to a service outside can be slow in the network, in its front end, in working through
the input, in producing the output or in a queue. One timing cannot tell. A ladder of probes can:
connect only; a request that does no work; the smallest real work; a realistic call. The realistic
call repeated with rising parallelism then separates queueing, where the first output comes later,
from sharing, where the output flows more slowly.
"""

from __future__ import annotations

import asyncio
import random
import statistics
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

#: ``await probe(first_output)`` makes one call and calls ``first_output()`` when the first piece
#: of the answer is there, if it has pieces.
Probe = Callable[[Callable[[], None]], Awaitable[object]]


class ProbeRefused(Exception):
    """A probe raises this when the service turns the call away. It is counted, not timed."""


@dataclass(frozen=True)
class Rung:
    name: str
    probe: Probe


@dataclass(frozen=True)
class LadderStep:
    """What one stage adds. ``difference`` is the estimate as computed, ``low`` and ``high`` its
    interval. ``seconds`` is the same number, or ``None`` if the stage cannot be told apart: the
    interval reaches zero or below, or fewer than three rounds gave a value.
    """

    name: str
    difference: float
    low: float
    high: float
    seconds: float | None

    def __str__(self) -> str:
        if self.seconds is None:
            return f"{self.name}: not separable"
        return f"{self.name}: {self.seconds:.4f} s ({self.low:.4f} to {self.high:.4f})"


@dataclass(frozen=True)
class ParallelLevel:
    """The realistic call, ``parallel`` at a time. ``first``: time to the first output. ``output``:
    from the first to the last, ``None`` if the probe never marks a first output. The changes are
    against one call at a time. ``queued``: the first output comes notably later. ``shared``: the
    output takes notably longer.
    """

    parallel: int
    first: float | None
    output: float | None
    first_change: LadderStep | None
    output_change: LadderStep | None
    queued: bool
    shared: bool


@dataclass(frozen=True)
class LadderReport:
    """``steps`` in the order of the ladder. ``errors`` and ``refused`` count by rung name, or
    ``name x4`` for a level.
    """

    steps: tuple[LadderStep, ...]
    levels: tuple[ParallelLevel, ...]
    calls: int
    errors: dict[str, int]
    refused: dict[str, int]


@dataclass
class _Series:
    """For each round the mean time to the first output and the mean time after it."""

    first: dict[int, float] = field(default_factory=dict)
    after: dict[int, float] = field(default_factory=dict)


def planned_calls(rungs: int, rounds: int, parallel: Sequence[int] = ()) -> int:
    """How many calls a climb makes: every rung once in each round, and every level above one."""
    return rounds * (rungs + sum(level for level in parallel if level > 1))


def _step(
    name: str,
    upper: dict[int, float],
    lower: dict[int, float] | None,
    resamples: int,
    confidence: float,
    draw: random.Random,
) -> LadderStep:
    """The difference of two medians, resampled over the rounds in which both have a value."""
    rounds = sorted(set(upper) & set(lower) if lower is not None else upper)
    if len(rounds) < 3:
        nan = float("nan")
        return LadderStep(name, nan, nan, nan, None)

    def difference(chosen: Sequence[int]) -> float:
        value = statistics.median(upper[r] for r in chosen)
        return value if lower is None else value - statistics.median(lower[r] for r in chosen)

    found = sorted(difference(draw.choices(rounds, k=len(rounds))) for _ in range(resamples))
    tail = int((1 - confidence) / 2 * (resamples - 1))
    low, high, estimate = found[tail], found[-1 - tail], difference(rounds)
    separable = estimate > 0 and low > 0
    return LadderStep(name, estimate, low, high, estimate if separable else None)


async def climb_ladder(
    rungs: Sequence[Rung],
    *,
    rounds: int,
    max_calls: int,
    parallel: Sequence[int] = (),
    clock: Callable[[], float] = time.perf_counter,
    time_limit: float = 60.0,
    resamples: int = 1000,
    confidence: float = 0.95,
    notable: float = 0.1,
    seed: int = 0,
) -> LadderReport:
    """Run every rung once in each of ``rounds`` rounds, in an order shuffled for each round, so
    that slow drift of the service falls on all of them alike.

    The last rung is the realistic call; in each round it is also run ``level`` at a time for
    every level of ``parallel`` above one. Every probe must do all that the one before it does,
    including opening its own connection, and must not pass through queues, pools or retries of
    your own client. :func:`planned_calls` says how many calls that is; ``ValueError`` before the
    first call if it is more than ``max_calls``. A call that raises, or takes longer than
    ``time_limit`` seconds, counts in ``errors`` and is not timed. Cancelling ends running calls.
    """
    if not rungs or len({rung.name for rung in rungs}) != len(rungs):
        raise ValueError("at least one rung, with different names")
    if rounds < 3 or resamples < 100 or not 0.5 <= confidence < 1 or notable < 0:
        raise ValueError(
            "rounds from 3, resamples from 100, confidence 0.5 up to 1, notable from 0"
        )
    if time_limit <= 0 or any(level < 1 for level in parallel):
        raise ValueError("time_limit above 0 and levels from 1")
    levels = sorted(set(parallel) | {1}) if parallel else []
    planned = planned_calls(len(rungs), rounds, levels)
    if planned > max_calls:
        raise ValueError(f"the climb takes {planned} calls, more than max_calls={max_calls}")

    errors: dict[str, int] = {}
    refused: dict[str, int] = {}
    calls = 0
    series = [_Series() for _ in rungs]
    above = {level: _Series() for level in levels if level > 1}

    async def call(rung: Rung, label: str) -> tuple[float, float | None] | None:
        nonlocal calls
        calls += 1
        marked: list[float] = []
        began = clock()

        def first_output() -> None:
            if not marked:
                marked.append(clock())

        try:
            async with asyncio.timeout(time_limit):
                await rung.probe(first_output)
        except ProbeRefused:
            refused[label] = refused.get(label, 0) + 1
        except Exception:
            errors[label] = errors.get(label, 0) + 1
        else:
            ended = clock()
            if not marked:
                return ended - began, None
            return marked[0] - began, ended - marked[0]
        return None

    def keep(into: _Series, number: int, timed: list[tuple[float, float | None]]) -> None:
        if timed:
            into.first[number] = statistics.fmean(first for first, _ in timed)
        after = [value for _, value in timed if value is not None]
        if after:
            into.after[number] = statistics.fmean(after)

    order = random.Random(seed)
    jobs = [(index, 0) for index in range(len(rungs))] + [(-1, level) for level in above]
    for number in range(rounds):
        order.shuffle(jobs)
        for index, level in jobs:
            if level:
                label = f"{rungs[-1].name} x{level}"
                found = await asyncio.gather(*(call(rungs[-1], label) for _ in range(level)))
                keep(above[level], number, [timed for timed in found if timed is not None])
            else:
                timed = await call(rungs[index], rungs[index].name)
                keep(series[index], number, [] if timed is None else [timed])

    draw = random.Random(seed + 1)

    def step(name: str, upper: dict[int, float], lower: dict[int, float] | None) -> LadderStep:
        return _step(name, upper, lower, resamples, confidence, draw)

    steps: list[LadderStep] = []
    for index, rung in enumerate(rungs):
        lower = series[index - 1].first if index else None
        steps.append(step(rung.name, series[index].first, lower))
        if series[index].after:
            steps.append(step(f"{rung.name}: output", series[index].after, None))

    report_levels = []
    alone = series[-1]
    for level in levels:
        at = alone if level == 1 else above[level]
        first = statistics.median(at.first.values()) if at.first else None
        output = statistics.median(at.after.values()) if at.after else None
        first_change = output_change = None
        queued = shared = False
        if level > 1:
            first_change = step(f"x{level}: first output later by", at.first, alone.first)
            if first_change.seconds is not None and alone.first:
                base = statistics.median(alone.first.values())
                queued = first_change.seconds > notable * base
            if at.after and alone.after:
                output_change = step(f"x{level}: output longer by", at.after, alone.after)
                if output_change.seconds is not None:
                    base = statistics.median(alone.after.values())
                    shared = output_change.seconds > notable * base
        report_levels.append(
            ParallelLevel(level, first, output, first_change, output_change, queued, shared)
        )
    return LadderReport(tuple(steps), tuple(report_levels), calls, errors, refused)
