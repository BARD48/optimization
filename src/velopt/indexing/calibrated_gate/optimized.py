"""A cheap score decides whether an expensive stage is worth running, with a known risk.

The threshold is not guessed. It is read from examples for which it is known whether the expensive
stage found something, so that at most a stated share of the good ones falls below it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TypeVar

R = TypeVar("R")


@dataclass(frozen=True)
class Calibration:
    """A threshold and what it did on the examples it was chosen from."""

    threshold: float
    useful: int  #: examples for which the expensive stage was worth it
    missed: int  #: useful examples below the threshold
    useless: int
    spared: int  #: useless examples below the threshold


def choose_threshold(
    examples: Iterable[tuple[float, bool]], *, miss_rate: float, min_useful: int = 50
) -> Calibration | None:
    """The highest threshold that misses at most ``miss_rate`` of the useful examples.

    ``examples`` are pairs of the cheap score and whether the expensive stage was useful for that
    input. They must be like the inputs to come, and must not come from a gate that already kept
    weak ones away. Scores equal to the threshold pass, so a tie is never split.

    The threshold is the useful score at place ``floor(miss_rate * (n + 1))`` from below. If new
    useful inputs are drawn from the same source as the ``n`` examples, the chance that one falls
    below it is at most ``miss_rate``, averaged over all such sets of examples.

    Returns ``None`` if there are fewer than ``min_useful`` useful examples, or too few to promise
    that rate at all, which are fewer than ``1 / miss_rate - 1``. Raises ``ValueError`` for a score
    that is NaN and a rate outside 0 to 1.
    """
    if not 0 < miss_rate < 1:
        raise ValueError("miss_rate must be above 0 and below 1")
    if min_useful < 1:
        raise ValueError("min_useful must be at least 1")
    useful: list[float] = []
    useless: list[float] = []
    for score, was_useful in examples:
        if math.isnan(score):
            raise ValueError("an example has the score NaN")
        (useful if was_useful else useless).append(score)
    place = math.floor(miss_rate * (len(useful) + 1) + 1e-9)
    if len(useful) < min_useful or place < 1:
        return None
    threshold = sorted(useful)[place - 1]
    return Calibration(
        threshold=threshold,
        useful=len(useful),
        missed=sum(score < threshold for score in useful),
        useless=len(useless),
        spared=sum(score < threshold for score in useless),
    )


class Gate:
    """Lets inputs through whose best cheap score reaches the threshold.

    Without a calibration everything passes: the stage always runs, as it did before there was a
    gate. A score that is NaN passes too, because nothing is known then. The object never changes,
    so threads can share it.
    """

    def __init__(self, calibration: Calibration | None) -> None:
        self.threshold = None if calibration is None else calibration.threshold

    def passes(self, scores: Iterable[float]) -> bool:
        """Whether at least one of the ``scores`` reaches the threshold.

        An input without any score has nothing to work on and passes only without a calibration.
        """
        if self.threshold is None:
            return True
        return any(not score < self.threshold for score in scores)

    def run(self, scores: Iterable[float], stage: Callable[[], R], otherwise: R) -> R:
        """The result of ``stage()``, or ``otherwise`` without calling it."""
        return stage() if self.passes(scores) else otherwise
