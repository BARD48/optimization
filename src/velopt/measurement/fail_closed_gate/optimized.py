"""Let an automatic comparison pass only if the comparison took place, completely.

A gate that looks for something worse finds nothing worse in an empty file. The candidate crashed,
a metric was renamed, half of the pairs are missing or not a number, and the build is green. Here
"pass" has to be earned: every metric with a limit must be there, with enough complete pairs. If
not, and nothing is clearly worse, the answer is "undecided", with an exit code of its own.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import median

Figures = Mapping[str, Sequence[float | None]]


@dataclass(frozen=True)
class MetricLimit:
    """How far candidate / reference may go: ``most`` for costs, ``least`` for qualities.

    ``MetricLimit(most=1.05)`` accepts 5 % more latency, ``MetricLimit(least=0.98)`` accepts 2 %
    less recall.
    """

    most: float | None = None
    least: float | None = None

    def __post_init__(self) -> None:
        given = [value for value in (self.most, self.least) if value is not None]
        if not given or not all(math.isfinite(value) and value > 0 for value in given):
            raise ValueError("a limit needs most or least, as a positive ratio")


@dataclass(frozen=True)
class GateDecision:
    """``verdict`` is ``pass``, ``fail`` or ``undecided``; ``reasons`` lists everything found.

    ``ratios`` holds the median ratio of each metric that could be compared.
    """

    verdict: str
    reasons: tuple[str, ...]
    ratios: Mapping[str, float]

    @property
    def exit_code(self) -> int:
        """0 pass, 1 fail, 3 undecided. 2 is left to wrong command lines."""
        return {"pass": 0, "fail": 1}.get(self.verdict, 3)


def _pair_ratio(reference: float, candidate: float) -> float:
    if reference == 0:
        return 1.0 if candidate == 0 else math.inf
    return candidate / reference


def _pairs(
    name: str, reference: Figures, candidate: Figures, min_pairs: int
) -> tuple[list[tuple[float, float]], str]:
    """The metric's pairs, and why they cannot be compared: an empty text if they can."""
    for side, figures in (("reference", reference), ("candidate", candidate)):
        if name not in figures:
            return [], f"{name}: missing in the {side}"
    first, second = reference[name], candidate[name]
    if len(first) != len(second):
        return [], f"{name}: {len(first)} reference values and {len(second)} of the candidate"
    pairs = [
        (a, b)
        for a, b in zip(first, second, strict=True)
        if a is not None and b is not None and 0 <= a < math.inf and 0 <= b < math.inf
    ]
    if len(pairs) < len(first):
        return [], f"{name}: {len(first) - len(pairs)} of {len(first)} pairs are incomplete"
    if len(pairs) < min_pairs:
        return [], f"{name}: {len(pairs)} pairs, {min_pairs} are needed"
    return pairs, ""


def decide(
    reference: Figures | None,
    candidate: Figures | None,
    limits: Mapping[str, MetricLimit],
    *,
    min_pairs: int = 5,
) -> GateDecision:
    """Compare the median ratio of the pairs of every metric that has a limit.

    Figures are not negative; position ``n`` on both sides belongs to the same case. Something
    clearly worse is a ``fail`` even if other metrics are missing. Metrics without a limit are
    ignored. Raises ``ValueError`` for ``min_pairs`` below 1, never for bad figures.
    """
    if min_pairs < 1:
        raise ValueError("min_pairs must be at least 1")
    gaps = [] if limits else ["no limits were given, so nothing was compared"]
    for side, figures in (("reference", reference), ("candidate", candidate)):
        if not figures:
            gaps.append(f"there are no figures of the {side}")
    worse: list[str] = []
    ratios: dict[str, float] = {}
    if reference and candidate:
        for name, limit in limits.items():
            pairs, gap = _pairs(name, reference, candidate, min_pairs)
            if gap:
                gaps.append(gap)
                continue
            ratio = ratios[name] = median(_pair_ratio(a, b) for a, b in pairs)
            if limit.most is not None and not ratio <= limit.most:
                worse.append(f"{name}: {ratio:.3g} times the reference, {limit.most:g} allowed")
            if limit.least is not None and not ratio >= limit.least:
                worse.append(f"{name}: {ratio:.3g} times the reference, {limit.least:g} needed")
    verdict = "fail" if worse else "undecided" if gaps else "pass"
    return GateDecision(verdict, (*worse, *gaps), ratios)
