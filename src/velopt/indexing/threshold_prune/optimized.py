"""Sum up a score part by part and stop as soon as the threshold is out of reach.

Every part of the score declares the most it can add. After each part, the sum so far plus the
maxima of the parts that remain is the best the item can still get. Below the threshold, the
remaining parts, usually the expensive ones, are not computed.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Generic, NamedTuple, TypeVar

T = TypeVar("T")


class BoundError(ValueError):
    """A part of the score gave more than the maximum it declares, or no number at all."""


@dataclass(frozen=True)
class ScorePart(Generic[T]):
    """One summand of a score. ``maximum`` is the most ``compute`` ever returns.

    Penalties are parts too: their values are negative and their maximum is 0 or less.
    """

    name: str
    maximum: float
    compute: Callable[[T], float]


class Scored(NamedTuple, Generic[T]):
    """An item that reached the threshold, with its full score."""

    item: T
    score: float


def score_above(
    items: Iterable[T], parts: Sequence[ScorePart[T]], threshold: float
) -> list[Scored[T]]:
    """The items whose parts add up to at least ``threshold``, in their original order.

    Parts are computed in the order given: put those that are cheap and can add much first. Raises
    :class:`BoundError` when a part exceeds its maximum, because items may then have been dropped
    wrongly, and ``ValueError`` for a maximum or a threshold that is not finite.
    """
    if not math.isfinite(threshold):
        raise ValueError("the threshold must be a finite number")
    for part in parts:
        if not math.isfinite(part.maximum):
            raise ValueError(f"part {part.name!r}: the maximum must be a finite number")
    # What the parts after this one can add at most, for each part.
    rest = [math.fsum(part.maximum for part in parts[at + 1 :]) for at in range(len(parts))]
    # Sums of floats depend on their order in the last digits. Give up only when it is clear.
    slack = 1e-12 * len(parts) * math.fsum([abs(threshold), *(abs(p.maximum) for p in parts)])
    steps = [
        (part.compute, part.maximum, threshold - more - slack, part.name)
        for part, more in zip(parts, rest, strict=True)
    ]
    found = []
    for item in items:
        score = 0.0
        for compute, maximum, needed, name in steps:
            value = compute(item)
            if not value <= maximum:
                raise BoundError(f"part {name!r} gave {value}, its maximum is {maximum}")
            score += value
            if score < needed:
                break
        else:
            if score >= threshold:
                found.append(Scored(item, score))
    return found
