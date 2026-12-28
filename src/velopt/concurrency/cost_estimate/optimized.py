"""Guess the cost of a job from what really causes it, and learn from how it turned out.

The size of a file says little: a small archive can unpack to gigabytes, a large photograph is one
picture. What drives the cost can usually be read cheaply before the start: pixels from an image's
header, unpacked size from an archive's directory, cells from a table's dimensions. The guess only
chooses a lane, so a wrong one costs time and nothing else.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class Estimate:
    """A guess and where it comes from. ``parts`` holds each driver's share before correction."""

    cost: float
    threshold: float
    correction: float
    parts: tuple[tuple[str, float], ...]

    @property
    def heavy(self) -> bool:
        return self.cost > self.threshold

    def explain(self) -> str:
        """One line for a log: the lane, the numbers, and the largest shares first."""
        shares = sorted(self.parts, key=lambda part: -part[1])
        return (
            f"{'heavy' if self.heavy else 'light'}: {self.cost:.4g} against {self.threshold:.4g} = "
            f"({' + '.join(f'{name} {share:.4g}' for name, share in shares)})"
            f" x {self.correction:.3g}"
        )


class CostModel:
    """cost = (base + sum of weight x driver) x correction, compared with ``threshold``.

    ``weights`` gives the cost of one unit of each driver, in any unit you like (seconds, bytes),
    which is then also the unit of ``base``, ``threshold`` and the outcomes. Weights cannot be
    negative, so more of a driver never makes a job look cheaper.

    ``learn`` moves the common correction towards the outcomes: ``rate`` is the weight of the newest
    one, and the correction stays between ``1 / max_correction`` and ``max_correction``, so neither
    one odd job nor a long row of them can turn the model upside down. Safe to use from threads.
    """

    def __init__(
        self,
        weights: Mapping[str, float],
        *,
        threshold: float,
        base: float = 0.0,
        rate: float = 0.1,
        max_correction: float = 4.0,
    ) -> None:
        if not weights:
            raise ValueError("at least one driver is needed")
        for name, value in (*weights.items(), ("base", base), ("threshold", threshold)):
            _check(name, value)
        if not 0 <= rate <= 1:
            raise ValueError("rate must be between 0 and 1")
        if not 1 <= max_correction < math.inf:
            raise ValueError("max_correction must be at least 1")
        self._weights = dict(weights)
        self._base = base
        self._threshold = threshold
        self._rate = rate
        self._limit = math.log(max_correction)
        self._log_correction = 0.0
        self._lock = Lock()

    @property
    def correction(self) -> float:
        return math.exp(self._log_correction)

    def estimate(self, drivers: Mapping[str, float]) -> Estimate:
        """Guess a job's cost. A driver that is left out counts as 0; an unknown one is an error."""
        unknown = drivers.keys() - self._weights.keys()
        if unknown:
            raise ValueError(f"no weight for {', '.join(sorted(unknown))}")
        for name, amount in drivers.items():
            _check(name, amount)
        parts = [(name, self._weights[name] * amount) for name, amount in drivers.items()]
        if self._base:
            parts.append(("base", self._base))
        correction = self.correction
        cost = sum(share for _, share in parts) * correction
        return Estimate(cost, self._threshold, correction, tuple(parts))

    def learn(self, estimate: Estimate, actual: float) -> None:
        """Report what a job with this estimate really cost."""
        _check("actual", actual)
        guessed = estimate.cost / estimate.correction
        if guessed == 0:
            return  # no factor can correct a guess of nothing
        ratio = actual / guessed
        # On a log scale, twice as much and half as much are equally far from right.
        target = -self._limit if ratio == 0 else math.log(ratio)
        target = max(-self._limit, min(self._limit, target))
        with self._lock:
            self._log_correction += self._rate * (target - self._log_correction)


def _check(name: str, value: float) -> None:
    if not 0 <= value < math.inf:  # also refuses "not a number"
        raise ValueError(f"{name} must be a number from 0 up, not {value!r}")
