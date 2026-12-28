"""Compare variants in a mirrored order (A B B A), so that a steady drift hurts both alike.

A laptop warms up, caches fill, a neighbour starts working: the later run is slower or faster for
reasons that have nothing to do with the code. In A A B B the whole drift lands on B. In A B B A a
drift that grows evenly adds the same to both, and cancels in the difference.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass


def mirrored(names: Sequence[str], rounds: int) -> list[str]:
    """``rounds`` times each name forward, then backward: A B C C B A, A B C C B A..."""
    if rounds < 1:
        raise ValueError("rounds must be at least 1")
    return [name for _ in range(rounds) for name in (*names, *reversed(names))]


@dataclass(frozen=True)
class Comparison:
    """Medians per variant, and each variant's ratio to the reference, pair by pair."""

    reference: str
    samples: Mapping[str, tuple[float, ...]]

    def median(self, name: str) -> float:
        return statistics.median(self.samples[name])

    def ratios(self, name: str) -> list[float]:
        """One ratio per half round: runs that stood next to each other are divided."""
        return [
            a / b for a, b in zip(self.samples[name], self.samples[self.reference], strict=True)
        ]

    def ratio(self, name: str) -> float:
        return statistics.median(self.ratios(name))

    def consistent(self, name: str) -> bool:
        """Whether every pair points the same way. If not, call it noise."""
        ratios = self.ratios(name)
        return all(ratio < 1 for ratio in ratios) or all(ratio > 1 for ratio in ratios)


def compare(
    variants: Mapping[str, Callable[[], float]], *, rounds: int = 3, warmup: int = 1
) -> Comparison:
    """Call the variants, each returning its own cost, in mirrored order. First is reference."""
    names = list(variants)
    if len(names) < 2:
        raise ValueError("at least two variants")
    for name in names:
        for _ in range(warmup):
            variants[name]()
    samples: dict[str, list[float]] = {name: [] for name in names}
    for name in mirrored(names, rounds):
        samples[name].append(variants[name]())
    return Comparison(names[0], {name: tuple(values) for name, values in samples.items()})
