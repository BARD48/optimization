"""Compare with and without a cache at many shares of repeats, not at one.

A cache costs a little on every request and saves much on every repeat. Tested with half of the
requests repeated it wins, tested without repeats it loses, and whoever chooses the workload
chooses the result. Here the share of repeats goes from zero upwards, each trace holds exactly the
stated share, both arms run the same trace in turns, and the answer is the share from which on the
cache pays. Compare *that* with the share in your own log.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from statistics import median

#: Runs a trace of keys from an empty cache and returns what that cost.
Arm = Callable[[Sequence[int]], float]


@dataclass(frozen=True)
class SweepPoint:
    """``ratio`` is the cost with the cache divided by the cost without it, at this share."""

    share: float
    ratio: float


@dataclass(frozen=True)
class Sweep:
    """``crossing`` is the share of repeats from which on the cache is cheaper.

    0 means that it always is, ``None`` that it is not at the largest share tested. The value is
    interpolated between the two points around it.
    """

    points: tuple[SweepPoint, ...]
    crossing: float | None


def repeat_trace(count: int, share: float, *, seed: int = 0) -> list[int]:
    """``count`` keys of which exactly ``round(count * share)`` occurred before.

    Which requests repeat and which earlier key they take is random; the same seed gives the same
    trace. The first request cannot repeat anything, so a share of 1 is not possible.
    """
    possible = count >= 1 and 0 <= share < 1
    repeats = round(count * share) if possible else 0
    if not possible or repeats > count - 1:
        raise ValueError(f"{count} requests cannot repeat with a share of {share}")
    pick = random.Random(seed)
    repeated = set(pick.sample(range(1, count), repeats))
    trace: list[int] = []
    fresh = 0
    for number in range(count):
        if number in repeated:
            trace.append(pick.randrange(fresh))
        else:
            trace.append(fresh)
            fresh += 1
    return trace


def _crossing(points: Sequence[SweepPoint]) -> float | None:
    if points[-1].ratio >= 1:
        return None
    for before, after in reversed(list(pairwise(points))):
        if before.ratio >= 1:  # the last point at which the cache does not pay
            way = (before.ratio - 1) / (before.ratio - after.ratio)
            return before.share + way * (after.share - before.share)
    return points[0].share


def sweep(
    without: Arm,
    with_cache: Arm,
    *,
    shares: Sequence[float] = (0.0, 0.05, 0.1, 0.2, 0.35, 0.5, 0.7, 0.9),
    count: int = 200,
    rounds: int = 4,
    seed: int = 0,
) -> Sweep:
    """Run both arms on ``rounds`` traces for each share, in changing order.

    Each round has its own trace, and both arms get the same one. The arms must begin with an
    empty cache every time. The ratio at a share is the median over the rounds. ``crossing`` is
    where the cache begins to pay *for good*: a single lucky point below it does not count.

    Raises ``ValueError`` for shares that do not start at 0 and rise, and for costs that are not
    above zero. Errors of the arms are passed on.
    """
    if len(shares) < 2 or shares[0] != 0 or any(b <= a for a, b in pairwise(shares)):
        raise ValueError("shares must start at 0 and rise")
    if rounds < 1:
        raise ValueError("rounds must be at least 1")
    points = []
    for place, share in enumerate(shares):
        ratios = []
        for turn in range(rounds):
            trace = repeat_trace(count, share, seed=seed + 1000 * place + turn)
            if turn % 2:
                cached, plain = with_cache(trace), without(trace)
            else:
                plain, cached = without(trace), with_cache(trace)
            if not (plain > 0 and cached > 0):
                raise ValueError("an arm returned a cost that is not above zero")
            ratios.append(cached / plain)
        points.append(SweepPoint(round(count * share) / count, median(ratios)))
    return Sweep(tuple(points), _crossing(points))
