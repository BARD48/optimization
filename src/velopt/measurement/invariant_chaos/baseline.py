"""The usual way: a few sequences written by hand, each checked at its end."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable, Mapping
from typing import TypeVar

from velopt.measurement.invariant_chaos.optimized import Action, Invariant

S = TypeVar("S")


def run_known_cases(
    make: Callable[[], S],
    actions: Mapping[str, Action[S]],
    invariants: Mapping[str, Invariant[S]],
    cases: Iterable[Iterable[str]],
) -> list[str]:
    """The broken invariants, with the case that broke them."""
    found = []
    for case in cases:
        system, names = make(), list(case)
        for name in names:
            actions[name](system, random.Random(0))
        found += [
            f"{name} after {', '.join(names)}"
            for name, holds in invariants.items()
            if holds(system) is False
        ]
    return found
