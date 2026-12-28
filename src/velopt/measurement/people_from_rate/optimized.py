"""How many people does a measured capacity carry?

A load test gives requests per second, reached by a number of simulated clients that send the next
request as soon as the last one is answered. Neither number is people. A person waits for the
answer, reads it, thinks, and only then asks again. So one unit of capacity carries the sustained
rate times the whole cycle of one person, less a margin for running below the edge (Little's law).
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass


class VoidEstimate(ValueError):
    """The latency limit was already broken at this rate, so the rate carries nobody well."""


@dataclass(frozen=True)
class PeopleEstimate:
    """People one unit carries, with what the figure rests on.

    ``low`` and ``high`` use the shortest and longest recorded pause. ``lower_bound``: the unit was
    not saturated, so it carries at least this many. ``pause_assumed``: the pause was not measured.
    ``void``: the latency limit was broken at this rate; there is no number then.
    """

    people: float | None
    low: float | None
    high: float | None
    pause_seconds: float
    lower_bound: bool
    pause_assumed: bool
    void: bool

    def units_for(self, population: int, *, cautious: bool = False) -> int:
        """Units for ``population`` active people, rounded up; ``cautious`` uses ``low``."""
        if population < 0:
            raise ValueError("population must not be negative")
        per_unit = self.low if cautious else self.people
        if per_unit is None:
            raise VoidEstimate("the latency limit was broken at the measured rate")
        return math.ceil(population / per_unit - 1e-9)

    def __str__(self) -> str:
        if self.void:
            return "void: the latency limit was broken at the measured rate"
        bound = "at least " if self.lower_bound else ""
        pause = "assumed" if self.pause_assumed else "recorded"
        return (
            f"{bound}{self.people:.0f} people per unit ({self.low:.0f} to {self.high:.0f}), "
            f"with a {pause} pause of {self.pause_seconds:g} s"
        )


def people_per_unit(
    sustained_rate: float,
    answer_seconds: float,
    *,
    pauses: Sequence[float] = (),
    assumed_pause: float | None = None,
    efficiency: float = 0.7,
    saturated: bool,
    within_latency_limit: bool,
) -> PeopleEstimate:
    """``sustained_rate * (answer_seconds + pause) * efficiency`` for one unit of capacity.

    ``sustained_rate`` is in requests per second, held over the run, and ``answer_seconds`` the
    time one request took at that rate. ``pauses`` are recorded gaps between an answer and the
    next request of the same person; their median is used and their smallest and largest give the
    range. Without any, ``assumed_pause`` is used and the estimate says so. ``efficiency`` is the
    share of the rate you are willing to plan with, above 0 up to 1.

    ``saturated``: whether the rate was the most the unit could do. ``within_latency_limit``:
    whether answers met your limit at that rate. Raises ``ValueError`` for impossible numbers.
    """
    numbers = [sustained_rate, answer_seconds, efficiency, *pauses]
    if assumed_pause is not None:
        numbers.append(assumed_pause)
    if not all(math.isfinite(number) and number >= 0 for number in numbers):
        raise ValueError("rates and times must be finite and not negative")
    if sustained_rate == 0 or not 0 < efficiency <= 1:
        raise ValueError("sustained_rate must be above 0 and efficiency in (0, 1]")
    if pauses:
        middle, shortest, longest = statistics.median(pauses), min(pauses), max(pauses)
    elif assumed_pause is not None:
        middle = shortest = longest = assumed_pause
    else:
        raise ValueError("give recorded pauses or an assumed_pause")

    def people(pause: float) -> float:
        return sustained_rate * (answer_seconds + pause) * efficiency

    void = not within_latency_limit
    return PeopleEstimate(
        None if void else people(middle),
        None if void else people(shortest),
        None if void else people(longest),
        middle,
        lower_bound=not saturated,
        pause_assumed=not pauses,
        void=void,
    )
