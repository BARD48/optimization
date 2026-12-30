"""The same slow requests, once waited for and once cut off by a time limit."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.measurement.share_within_target.baseline import share_of_successes
from velopt.measurement.share_within_target.optimized import share_within

TARGET = 1.0


@dataclass(frozen=True)
class Load:
    patient: list[float | None]
    #: The same requests, but whatever takes longer than the limit fails.
    limited: list[float | None]


@dataclass(frozen=True)
class Outcome:
    patient: Any
    limited: Any


def make_load(count: int, limit: float = 1.2, seed: int = 1) -> Load:
    pick = random.Random(seed)
    patient: list[float | None] = [
        None if pick.random() < 0.01 else pick.lognormvariate(-0.7, 0.8) for _ in range(count)
    ]
    return Load(patient, [v if v is not None and v <= limit else None for v in patient])


def _both(judge: Callable[[list[float | None], float], Any]) -> Callable[[Load], Outcome]:
    return lambda load: Outcome(judge(load.patient, TARGET), judge(load.limited, TARGET))


def agree(expected: Outcome, result: Outcome) -> bool:
    """Both count the same requests as finished in time and the same ones as failed."""
    return all(
        (a.within, a.failed) == (b.within, b.failed) and b.low <= b.share <= b.high
        for a, b in ((expected.patient, result.patient), (expected.limited, result.limited))
    )


SUITE = Suite(
    technique="measurement.share_within_target",
    variants=(
        Variant("share of successes", _both(share_of_successes)),
        Variant("share of all requests", _both(share_within)),
    ),
    datasets={
        "small": lambda: make_load(5_000),
        "medium": lambda: make_load(50_000),
        "large": lambda: make_load(500_000),
    },
    equivalent=agree,
    observe=lambda outcome: {
        "waited_for_pct": round(100 * outcome.patient.share, 1),
        "cut_off_pct": round(100 * outcome.limited.share, 1),
    },
    time_is_secondary=True,
    notes="both loads finish the same requests in time, so their two shares should be equal",
)
