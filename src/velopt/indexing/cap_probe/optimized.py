"""Find out that there are too many candidates before scoring any of them."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import islice
from typing import Generic, TypeVar

Key = TypeVar("Key")


@dataclass(frozen=True)
class CappedMatches(Generic[Key]):
    """``matches`` are (key, score). ``overflowed`` says that they come from the other path."""

    matches: list[tuple[Key, float]]
    overflowed: bool
    scored: int  #: how many candidates were scored here


def matches_or_overflow(
    keys: Iterable[Key],
    cap: int,
    score: Callable[[Key], float],
    on_overflow: Callable[[], list[tuple[Key, float]]],
) -> CappedMatches[Key]:
    """Score all candidates if there are at most ``cap``; otherwise take the other path.

    At most ``cap + 1`` keys are read. The last of them only proves that there are too many: then
    nothing is scored, ``on_overflow()`` gives the answer, and the result says so. Otherwise every
    key is scored, in the order of ``keys``. No key is ever left out silently.

    Pass keys, not full rows, and let ``score`` load what it needs. A generator that is given as
    ``keys`` is not closed here. Exceptions from the three arguments are passed on.
    """
    if cap < 0:
        raise ValueError("cap must not be negative")
    candidates = list(islice(keys, cap + 1))
    if len(candidates) > cap:
        return CappedMatches(on_overflow(), True, 0)
    return CappedMatches([(key, score(key)) for key in candidates], False, len(candidates))
