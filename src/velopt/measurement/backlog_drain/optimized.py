"""The rate of a consumer from the middle of a backlog.

While jobs wait, the consumer is as busy as it can be, and the arrival rate hides nothing. The
start of such a run (connections, warm-up, first jobs not yet done) and its end (only some workers
still busy) are not capacity. So the rate is taken between an early and a late share of the
completions.
"""

from __future__ import annotations

import asyncio
import math
import random
from bisect import bisect_right
from collections.abc import Awaitable, Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import TypeVar

T = TypeVar("T")

MIN_JOBS = 30
JOBS_PER_WORKER = 10
MIN_SEGMENTS = 5
MAX_SEGMENTS = 20


@dataclass(frozen=True)
class Completion:
    """One attempt at a job, ended at ``at``. ``job`` tells repeats of the same job apart."""

    job: Hashable
    at: float
    ok: bool = True


@dataclass(frozen=True)
class DrainRate:
    """``rate`` is jobs done for each unit of time between the two marks.

    ``interval`` shows how much the rate depends on which jobs fell where; ``None`` if the window
    is too short to cut into segments. ``drift`` is the rate of the second half of the window over
    that of the first; ``steady`` is ``False`` when it is further from 1 than allowed, and then
    there is no single capacity to report. ``failed`` and ``repeated`` count attempts that are not
    part of the rate.
    """

    rate: float
    interval: tuple[float, float] | None
    drift: float
    steady: bool
    window_jobs: int
    window_time: float
    segment_rates: tuple[float, ...]
    done: int
    failed: int
    repeated: int


def _between(times: Sequence[float], start: float, end: float) -> int:
    """Completions after ``start`` up to and including ``end``."""
    return bisect_right(times, end) - bisect_right(times, start)


def _segments(times: Sequence[float], lo: int, hi: int, count: int) -> list[tuple[int, float]]:
    """(jobs, time) of pieces that follow one another. Equal times are never cut apart."""
    edges = [times[lo + (hi - lo) * step // count] for step in range(count + 1)]
    return [
        (_between(times, start, end), end - start) for start, end in pairwise(edges) if end > start
    ]


def drain_rate(
    completions: Iterable[Completion],
    *,
    workers: int,
    low: float = 0.1,
    high: float = 0.9,
    dry_at: float | None = None,
    drift_limit: float = 0.1,
    confidence: float = 0.95,
    resamples: int = 2000,
    seed: int = 0,
) -> DrainRate:
    """The rate between the ``low`` and the ``high`` share of the jobs that were done.

    A job counts once, at its first successful end. ``dry_at`` is the moment when the queue was
    first found empty; the late mark must come before it. ``workers`` is how many jobs can be
    worked on at once.

    ``ValueError`` if there are fewer than ``MIN_JOBS`` jobs or ``JOBS_PER_WORKER`` for each
    worker, if fewer than ``workers`` completions lie before the early or after the late mark, if
    the backlog ran dry too early, if the window takes no time, and for impossible arguments.
    """
    if workers < 1 or not 0 < low < high < 1 or resamples < 100 or not 0 < confidence < 1:
        raise ValueError("workers from 1, 0 < low < high < 1, resamples from 100")
    ordered = sorted(completions, key=lambda c: c.at)
    if any(not math.isfinite(c.at) for c in ordered):
        raise ValueError("completion times must be finite")
    seen: set[Hashable] = set()
    times: list[float] = []
    failed = repeated = 0
    for completion in ordered:
        if not completion.ok:
            failed += 1
        elif completion.job in seen:
            repeated += 1
        else:
            seen.add(completion.job)
            times.append(completion.at)
    jobs = len(times)
    needed = max(MIN_JOBS, JOBS_PER_WORKER * workers)
    if jobs < needed:
        raise ValueError(f"{jobs} jobs done; {workers} workers need at least {needed}")
    lo, hi = int(low * jobs), int(high * jobs)
    if lo < workers or jobs - 1 - hi < workers - 1:
        raise ValueError("fewer completions than workers outside of a mark: widen the margins")
    start, end = times[lo], times[hi]
    if dry_at is not None and dry_at <= end:
        raise ValueError("the backlog ran dry before the late mark: fill more jobs")
    if end <= start:
        raise ValueError("the window takes no time: the clock is too coarse or jobs came in one")
    count = _between(times, start, end)
    rate = count / (end - start)

    middle = times[(lo + hi) // 2]
    if not start < middle < end:
        raise ValueError("too few different completion times in the window")
    first = _between(times, start, middle) / (middle - start)
    second = _between(times, middle, end) / (end - middle)

    pieces = min(MAX_SEGMENTS, count // (2 * workers))
    segments = _segments(times, lo, hi, pieces) if pieces >= MIN_SEGMENTS else []
    interval = None
    if len(segments) >= MIN_SEGMENTS:
        pick = random.Random(seed)
        rates = []
        for _ in range(resamples):
            drawn = pick.choices(segments, k=len(segments))
            rates.append(sum(n for n, _ in drawn) / sum(t for _, t in drawn))
        rates.sort()
        outside = int((1 - confidence) / 2 * resamples)
        interval = (rates[outside], rates[-1 - outside])
    return DrainRate(
        rate=rate,
        interval=interval,
        drift=second / first,
        steady=abs(second / first - 1) <= drift_limit,
        window_jobs=count,
        window_time=end - start,
        segment_rates=tuple(n / t for n, t in segments),
        done=jobs,
        failed=failed,
        repeated=repeated,
    )


@dataclass(frozen=True)
class Drain:
    """What happened while the backlog was worked off. ``Completion.job`` is the position of the
    job in the input; ``errors`` holds the exceptions of the failed ones by that position.
    """

    completions: tuple[Completion, ...]
    started: float
    dry_at: float
    errors: tuple[tuple[int, Exception], ...]


async def drain_backlog(
    jobs: Iterable[T],
    handle: Callable[[T], Awaitable[object]],
    *,
    workers: int,
    seed: int | None = 0,
    timeout: float,
    clock: Callable[[], float] | None = None,
) -> Drain:
    """Fill a backlog with all of ``jobs``, then start ``workers`` tasks that work it off.

    With a ``seed`` the jobs are taken in a random order that the seed fixes, so that long jobs
    do not bunch at one end; ``None`` keeps the given order. An ``Exception`` of ``handle`` makes
    a failed completion; it is not tried again. ``TimeoutError`` after ``timeout`` seconds.
    Cancellation stops all workers and passes on. ``clock`` is that of the event loop by default.
    """
    if workers < 1 or not timeout > 0:
        raise ValueError("workers from 1 and a positive timeout")
    now = clock or asyncio.get_running_loop().time
    backlog = list(enumerate(jobs))
    if not backlog:
        raise ValueError("there must be jobs")
    if seed is not None:
        random.Random(seed).shuffle(backlog)
    backlog.reverse()  # workers take from the end
    completions: list[Completion] = []
    errors: list[tuple[int, Exception]] = []
    dry_at = math.inf

    async def work() -> None:
        nonlocal dry_at
        while backlog:
            number, job = backlog.pop()
            if not backlog:
                dry_at = now()
            try:
                await handle(job)
            except Exception as error:
                errors.append((number, error))
                completions.append(Completion(number, now(), ok=False))
            else:
                completions.append(Completion(number, now()))
            await asyncio.sleep(0)  # a handler that never waits must not starve the others

    started = now()
    async with asyncio.timeout(timeout):
        async with asyncio.TaskGroup() as group:
            for _ in range(workers):
                group.create_task(work())
    return Drain(tuple(completions), started, dry_at, tuple(errors))
