"""Correct a comparison for the speed of the machine, with the speed recorded run by run.

A machine that warms up or shares its processor runs at a changing speed. Interleaving the runs
still leaves one variant with more of the slow ones, and dropping the runs that drifted can leave
nothing to compare. If the speed of every run is known (the clock of the processor, or the time of
a small fixed piece of work, turned round), it can be accounted for instead: one straight line
through the logarithms, ``log measure = a + b * log speed + effect * variant``, fitted over all
runs.

The correction is only right if the variant does not change the speed, and only as good as the
speed readings.
"""

from __future__ import annotations

import math
import random
from collections.abc import Hashable, Iterator, Sequence
from dataclasses import dataclass
from itertools import combinations, product

MIN_RUNS = 3  # of each variant
MIN_FREEDOM = 3  # runs left over after everything that is fitted
_SPEED_NOTICED = math.log(1.01)  # a smaller difference of speed is not worth a warning
_NOTHING = 1e-9  # a logarithm this small is rounding, not an effect


@dataclass(frozen=True)
class SpeedRun:
    """One run: what it cost, how fast the machine was meanwhile, and its pair or block.

    ``speed`` is higher on a faster machine: a clock rate, or 1 / seconds of a fixed piece of work.
    """

    variant: str
    measure: float
    speed: float
    block: Hashable | None = None


@dataclass(frozen=True)
class SpeedAdjusted:
    """Ratios of ``candidate`` over ``reference``. ``raw`` is as measured, ``ratio`` as corrected.

    ``verdict`` is ``lower``, ``higher`` or ``undecided``. ``ratio``, ``low``, ``high`` and ``p``
    are ``None`` if nothing can be estimated (``reason`` says why). ``exponent`` is ``b``, ``None``
    if the speed did not vary. ``explained`` is the share of the spread left by the variants that
    the speed accounts for. ``speed_ratio`` is the candidate's speed over the reference's.
    """

    raw: float
    ratio: float | None
    low: float | None
    high: float | None
    exponent: float | None
    explained: float
    p: float | None
    speed_ratio: float
    runs: int
    confidence: float
    verdict: str
    warnings: tuple[str, ...]
    reason: str = ""


def _central(t: float, freedom: int) -> float:
    """P(|T| < t) for Student's t with a whole number of degrees of freedom (a finite sum)."""
    angle = math.atan(t / math.sqrt(freedom))
    cos2 = math.cos(angle) ** 2
    odd = freedom % 2
    term = math.cos(angle) if odd else 1.0
    total = 0.0
    for step in range((freedom - 1) // 2 if odd else freedom // 2):
        total += term
        above = 2 * step + 2 if odd else 2 * step + 1
        term *= cos2 * above / (above + 1)
    if odd:
        return 2 / math.pi * (angle + math.sin(angle) * total)
    return math.sin(angle) * total


def student_quantile(confidence: float, freedom: int) -> float:
    """The ``t`` that a two-sided interval of this confidence reaches to."""
    if not 0 < confidence < 1 or freedom < 1:
        raise ValueError("confidence must be between 0 and 1, freedom at least 1")
    low, high = 0.0, 1.0
    while _central(high, freedom) < confidence and high < 1e12:
        high *= 2
    for _ in range(100):
        middle = (low + high) / 2
        low, high = (middle, high) if _central(middle, freedom) < confidence else (low, middle)
    return high


def _centred(values: Sequence[float], groups: Sequence[Sequence[int]]) -> list[float]:
    """Each value minus the mean of its block."""
    result = [0.0] * len(values)
    for group in groups:
        mean = math.fsum(values[i] for i in group) / len(group)
        for i in group:
            result[i] = values[i] - mean
    return result


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return math.fsum(x * y for x, y in zip(a, b, strict=True))


class _Model:
    """Least squares with a dummy per block, by first taking the block means out of everything."""

    def __init__(self, y: list[float], z: list[float], groups: list[list[int]]) -> None:
        self.groups, self.y, self.z = groups, _centred(y, groups), _centred(z, groups)
        self.syy, self.szz = _dot(self.y, self.y), _dot(self.z, self.z)
        self.szy = _dot(self.z, self.y)
        self.varies = self.szz > 1e-18 * len(y)
        self.freedom = len(y) - len(groups) - (2 if self.varies else 1)

    def fit(self, chosen: Sequence[int], sxx: float) -> tuple[float, float, float, float] | None:
        """Effect, its standard error, the exponent and what is left over, or ``None``.

        ``chosen`` are the runs of the candidate. ``None``: variant and speed cannot be told apart.
        """
        sxz = math.fsum(self.z[i] for i in chosen)
        sxy = math.fsum(self.y[i] for i in chosen)
        if not self.varies:
            effect, exponent = sxy / sxx, 0.0
            left = self.syy - effect * sxy
            spread = 1 / sxx
        else:
            det = sxx * self.szz - sxz * sxz
            if det <= 1e-9 * sxx * self.szz:
                return None
            effect = (self.szz * sxy - sxz * self.szy) / det
            exponent = (sxx * self.szy - sxz * sxy) / det
            left = self.syy - effect * sxy - exponent * self.szy
            spread = self.szz / det
        left = max(0.0, left)
        if left <= 1e-20 * len(self.y):
            left = 0.0
        error = math.sqrt(left / self.freedom * spread)
        return (0.0 if abs(effect) < _NOTHING else effect), error, exponent, left


def _assignments(
    groups: list[list[int]], counts: list[int], wanted: int, seed: int
) -> tuple[bool, Iterator[list[int]]]:
    """Which runs could have been the candidate's: all ways, or a seeded sample of them."""
    ways = 1
    for group, count in zip(groups, counts, strict=True):
        ways *= math.comb(len(group), count)
    if ways <= wanted:
        each = [list(combinations(g, k)) for g, k in zip(groups, counts, strict=True)]
        return True, ([i for part in parts for i in part] for parts in product(*each))
    pick = random.Random(seed)
    return False, (
        [i for g, k in zip(groups, counts, strict=True) for i in pick.sample(g, k)]
        for _ in range(wanted)
    )


def _statistic(effect: float, error: float) -> float:
    if error:
        return abs(effect) / error
    return math.inf if effect else 0.0


def adjust_for_speed(
    runs: Sequence[SpeedRun],
    *,
    reference: str,
    candidate: str,
    confidence: float = 0.95,
    permutations: int = 2000,
    seed: int = 0,
) -> SpeedAdjusted:
    """The candidate's measure over the reference's at equal speed, with an interval.

    Either every run has a ``block`` (the variants are then compared inside of blocks, and labels
    are permuted inside of them) or none has. Raises ``ValueError`` for figures that are not
    positive and finite, another variant than the two, fewer than three runs of one, or blocks on
    some runs only. A pure function; safe for threads.
    """
    if reference == candidate:
        raise ValueError("reference and candidate must have different names")
    if not 0 < confidence < 1 or permutations < 100:
        raise ValueError("confidence must be between 0 and 1, permutations at least 100")
    for run in runs:
        if run.variant not in (reference, candidate):
            raise ValueError(f"a run of {run.variant!r}: only the two variants are compared")
        if not (0 < run.measure < math.inf and 0 < run.speed < math.inf):
            raise ValueError("measure and speed must be positive and finite")
    is_candidate = [run.variant == candidate for run in runs]
    if min(sum(is_candidate), len(runs) - sum(is_candidate)) < MIN_RUNS:
        raise ValueError(f"at least {MIN_RUNS} runs of each variant are needed")
    if len({run.block is None for run in runs}) > 1:
        raise ValueError("either every run has a block or none has")

    blocks: dict[Hashable, list[int]] = {}
    for index, run in enumerate(runs):
        blocks.setdefault(run.block, []).append(index)
    groups = list(blocks.values())
    counts = [sum(is_candidate[i] for i in group) for group in groups]
    chosen = [i for i, mine in enumerate(is_candidate) if mine]
    sxx = math.fsum(k - k * k / len(g) for g, k in zip(groups, counts, strict=True))
    log_speed = [math.log(run.speed) for run in runs]
    model = _Model([math.log(run.measure) for run in runs], log_speed, groups)

    def undecided(raw: float, speed_ratio: float, reason: str) -> SpeedAdjusted:
        return SpeedAdjusted(
            raw, None, None, None, None, 0.0, None, speed_ratio, len(runs), confidence,
            "undecided", (), reason,
        )  # fmt: skip

    if sxx <= 0:
        return undecided(math.nan, math.nan, "no block holds runs of both variants")
    raw = math.exp(math.fsum(model.y[i] for i in chosen) / sxx)
    speed_effect = math.fsum(model.z[i] for i in chosen) / sxx
    speed_ratio = math.exp(speed_effect)
    if model.freedom < MIN_FREEDOM:
        return undecided(raw, speed_ratio, "too few runs for everything that has to be fitted")
    found = model.fit(chosen, sxx)
    if found is None:
        return undecided(raw, speed_ratio, "speed and variant cannot be told apart")
    effect, error, exponent, left = found
    reach = student_quantile(confidence, model.freedom) * error
    low, high = effect - reach, effect + reach

    observed = _statistic(effect, error)
    exact, assignments = _assignments(groups, counts, permutations, seed)
    hits = total = 0
    for other in assignments:
        again = model.fit(other, sxx)
        total += 1
        # A labelling in which nothing can be fitted counts against the finding.
        hits += again is None or _statistic(again[0], again[1]) >= observed * (1 - 1e-9)
    p = hits / total if exact else (hits + 1) / (total + 1)

    without = max(0.0, model.syy - math.log(raw) ** 2 * sxx)
    explained = max(0.0, 1 - left / without) if model.varies and without > 0 else 0.0
    warnings = []
    if model.varies:
        left_speed = max(0.0, model.szz - speed_effect**2 * sxx)
        freedom = len(runs) - len(groups) - 1
        noise = math.sqrt(left_speed / freedom / sxx)
        if abs(speed_effect) > max(_SPEED_NOTICED, student_quantile(confidence, freedom) * noise):
            warnings.append(
                "the speed differs between the variants: if the variant causes that, "
                "the correction removes a real effect"
            )
        mine = [log_speed[i] for i in chosen]
        others = [z for z, is_mine in zip(log_speed, is_candidate, strict=True) if not is_mine]
        if min(mine) > max(others) or max(mine) < min(others):
            warnings.append(
                "the speeds of the variants do not overlap: the correction rests on the model alone"
            )
    verdict = "higher" if low > 0 else "lower" if high < 0 else "undecided"
    return SpeedAdjusted(
        raw=raw,
        ratio=math.exp(effect),
        low=math.exp(low),
        high=math.exp(high),
        exponent=exponent if model.varies else None,
        explained=explained,
        p=p,
        speed_ratio=speed_ratio,
        runs=len(runs),
        confidence=confidence,
        verdict=verdict,
        warnings=tuple(warnings),
    )
