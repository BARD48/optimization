"""Comparing means against comparing with the noise first, on costs whose true ratio is known."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.noise_floor import baseline, optimized

#: True ratio of the costs -> the verdict it deserves.
TRUTHS = {1.0: "no difference", 0.8: "lower", 2.0: "higher"}


@dataclass(frozen=True)
class Claims:
    of_double_cost: tuple[str, ...]
    false_claims: int
    missed: int


def noisy(cost: float, seed: str) -> Callable[[], float]:
    """A variant whose runs vary by about 8 % around ``cost``."""
    pick = random.Random(seed)
    return lambda: cost * pick.lognormvariate(0, 0.08)


def _judge(
    compare: Callable[[Callable[[], float], Callable[[], float]], str], trials: int
) -> Claims:
    found = {
        truth: [
            compare(noisy(1.0, f"reference {truth} {n}"), noisy(truth, f"candidate {truth} {n}"))
            for n in range(trials)
        ]
        for truth in TRUTHS
    }
    return Claims(
        of_double_cost=tuple(found[2.0]),
        false_claims=sum(verdict != "no difference" for verdict in found[1.0]),
        missed=sum(verdict != "lower" for verdict in found[0.8]),
    )


def _means(trials: int) -> Claims:
    return _judge(lambda a, b: baseline.compare(a, b)[1], trials)


def _against_noise(trials: int) -> Claims:
    return _judge(lambda a, b: optimized.against_noise(a, b).verdict, trials)


SUITE = Suite(
    technique="measurement.noise_floor",
    variants=(Variant("compare means", _means), Variant("against the noise", _against_noise)),
    datasets={"small": lambda: 2, "medium": lambda: 8, "large": lambda: 30},
    equivalent=lambda a, b: a.of_double_cost == b.of_double_cost,
    observe=lambda claims: {
        "false_claims": claims.false_claims,
        "missed": claims.missed,
        "of": len(claims.of_double_cost),
    },
    time_is_secondary=True,
    notes="false_claims: equal variants called different; missed: a 20 % saving not found",
)
