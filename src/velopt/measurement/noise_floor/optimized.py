"""Find out what this machine reports for "no difference" before believing any difference.

Two runs of the same code never take the same time. How far their ratio strays from 1 depends on the
machine, the hour and the code, so it cannot be looked up: it has to be measured, by comparing a
variant with itself in exactly the way the two variants are compared later. A difference that stays
inside of that is reported as none.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass

MIN_PAIRS = 6
_ROUNDS = 500


@dataclass(frozen=True)
class NoiseFloor:
    """``floor`` is relative: 0.03 means that ratios from 1/1.03 to 1.03 say nothing."""

    floor: float
    ratios: tuple[float, ...]

    def verdict(self, ratio: float) -> str:
        """``lower``, ``higher`` or ``no difference`` for a ratio of candidate to reference."""
        if ratio <= 0:
            raise ValueError("a ratio of costs must be positive")
        if abs(math.log(ratio)) <= math.log1p(self.floor):
            return "no difference"
        return "lower" if ratio < 1 else "higher"


@dataclass(frozen=True)
class NoiseVerdict:
    """The candidate's cost divided by the reference's, and what may be said about it."""

    ratio: float
    floor: float
    verdict: str


def _log_ratios(
    reference: Callable[[], float], candidate: Callable[[], float], pairs: int
) -> list[float]:
    """Costs of neighbouring runs divided, with the order inside of a pair changing every time."""
    logs = []
    for pair in range(pairs):
        if pair % 2:
            second, first = candidate(), reference()
        else:
            first, second = reference(), candidate()
        if first <= 0 or second <= 0:
            raise ValueError("costs must be positive")
        logs.append(math.log(second / first))
    return logs


def _floor(logs: Sequence[float], confidence: float, seed: int) -> float:
    """What the median of as many pairs reaches when there is nothing to find.

    In a comparison of a variant with itself the two sides are exchangeable, so every ratio may be
    turned round. Drawing pairs again and again, with random sides, shows how far medians stray.
    """
    pick, count = random.Random(seed), len(logs)
    either_side = [*logs, *(-value for value in logs)]
    strayed = []
    for _ in range(_ROUNDS):
        drawn = sorted(pick.choices(either_side, k=count))
        strayed.append(abs(drawn[(count - 1) // 2] + drawn[count // 2]) / 2)
    strayed.sort()
    return math.expm1(strayed[min(_ROUNDS - 1, math.ceil(confidence * _ROUNDS))])


def noise_floor(
    cost: Callable[[], float], *, pairs: int = 20, confidence: float = 0.95, seed: int = 0
) -> NoiseFloor:
    """Compare ``cost`` with itself. It runs the variant once and returns what the run cost.

    The floor holds for a comparison of the same number of ``pairs`` that uses the median ratio of
    neighbouring runs, such as :func:`against_noise`.
    """
    if pairs < MIN_PAIRS:
        raise ValueError(f"at least {MIN_PAIRS} pairs are needed to know the noise")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1")
    logs = _log_ratios(cost, cost, pairs)
    return NoiseFloor(_floor(logs, confidence, seed), tuple(map(math.exp, logs)))


def against_noise(
    reference: Callable[[], float],
    candidate: Callable[[], float],
    *,
    pairs: int = 20,
    confidence: float = 0.95,
    seed: int = 0,
) -> NoiseVerdict:
    """Measure the noise of ``reference``, then compare ``candidate`` with it.

    The reference runs three times ``pairs`` times, the candidate ``pairs`` times.
    """
    known = noise_floor(reference, pairs=pairs, confidence=confidence, seed=seed)
    ratio = math.exp(statistics.median(_log_ratios(reference, candidate, pairs)))
    return NoiseVerdict(ratio, known.floor, known.verdict(ratio))
