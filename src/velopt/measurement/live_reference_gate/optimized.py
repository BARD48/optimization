"""Gate a change on its difference to a reference that runs in the same session.

"The score must be at least 0.82" was true on the day somebody measured 0.84. Since then the data
grew, the machine changed, and the floor stops good changes or lets bad ones through. Here the
reference runs again, next to the candidate, and only their difference counts. How large a
difference has to be follows from the reference itself: it runs twice in every round, and what its
two runs differ by is noise. If that noise could hide the loss that matters, the answer is
"undecided".
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from statistics import NormalDist, fmean

MIN_ROUNDS = 6


@dataclass(frozen=True)
class ReferenceVerdict:
    """``verdict`` is ``pass``, ``fail`` or ``undecided``.

    ``loss`` is how much worse the candidate was on average; negative if it was better. A loss
    above ``tolerance`` is not noise. ``detectable`` is the loss that would have been noticed with
    high probability. ``level`` is the mean of the reference in this session.
    """

    verdict: str
    loss: float
    tolerance: float
    detectable: float
    level: float
    reason: str


def _t_quantile(probability: float, freedom: int) -> float:
    """Student's t from the normal quantile, by the expansion of Cornish and Fisher."""
    z = NormalDist().inv_cdf(probability)
    return (
        z
        + (z**3 + z) / (4 * freedom)
        + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * freedom**2)
        + (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / (384 * freedom**3)
    )


def gate_against_reference(
    reference: Callable[[], float],
    candidate: Callable[[], float],
    *,
    must_see: float,
    rounds: int = 12,
    false_alarm: float = 0.05,
    higher_is_better: bool = True,
) -> ReferenceVerdict:
    """Run both in turns and judge the candidate by its difference to the reference.

    Each function runs its version once and returns the score, or the cost if ``higher_is_better``
    is false. ``must_see`` is the smallest loss that must not get through, in the same unit. The
    reference runs twice and the candidate once in each round, in changing order.

    ``false_alarm`` is the probability with which a candidate that is no worse fails. A session in
    which a loss of ``must_see`` could stay unnoticed with a higher probability than that is
    ``undecided``, unless the loss that was found is clear anyway. So is one with a score that is
    not a finite number. Errors of the two functions are passed on. Raises ``ValueError`` for
    impossible arguments.
    """
    if rounds < MIN_ROUNDS or not must_see > 0:
        raise ValueError(f"rounds must be at least {MIN_ROUNDS} and must_see above 0")
    if not 0.001 <= false_alarm < 0.5:
        raise ValueError("false_alarm must be from 0.001 up to 0.5")
    losses, repeats, levels = [], [], []
    for turn in range(rounds):
        if turn % 3 == 0:
            first, score, second = reference(), candidate(), reference()
        elif turn % 3 == 1:
            score, first, second = candidate(), reference(), reference()
        else:
            first, second, score = reference(), reference(), candidate()
        level = (first + second) / 2
        losses.append(level - score if higher_is_better else score - level)
        repeats.append(first - second)
        levels.append(level)
    if not all(map(math.isfinite, (*losses, *repeats))):
        reason = "a score was not a finite number"
        return ReferenceVerdict("undecided", math.nan, math.nan, math.nan, math.nan, reason)

    loss, level = fmean(losses), fmean(levels)
    # Two runs differ by twice the variance of one; a run and the mean of two by one and a half.
    variance = sum(difference**2 for difference in repeats) / (2 * rounds)
    spread = math.sqrt(1.5 * variance / rounds)
    # Without any noise, the last digits of the arithmetic are still no loss.
    tolerance = max(_t_quantile(1 - false_alarm, rounds) * spread, 1e-12 * max(abs(level), 1e-300))
    detectable = 2 * tolerance
    if loss > tolerance:
        verdict, reason = "fail", f"worse by {loss:.4g}; noise explains {tolerance:.4g}"
    elif detectable > must_see:
        verdict = "undecided"
        reason = f"too noisy: a loss below {detectable:.4g} can hide, {must_see:g} must be seen"
    else:
        verdict, reason = "pass", f"no loss beyond the noise of {tolerance:.4g}"
    return ReferenceVerdict(verdict, loss, tolerance, detectable, level, reason)
