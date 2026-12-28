"""Cut a list that is ordered by score only, so that equal scores at the cut do no harm."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import pairwise
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class StableTop(Generic[T]):
    """The best rows, highest score first, equal scores by key.

    ``complete`` is ``False`` if there were more ties at the cut than could be read: which of the
    rows with the ``boundary`` score are in the answer then depends on the source.
    """

    rows: list[T]
    complete: bool
    read: int  #: rows taken from the source
    boundary: float | None  #: the score of the last row, ``None`` without rows


def top_k_with_ties(
    rows: Iterable[T],
    k: int,
    *,
    score: Callable[[T], float],
    key: Callable[[T], Any],
    max_extra: int = 1000,
) -> StableTop[T]:
    """The best ``k`` rows of a source that is ordered by falling score and by nothing else.

    After ``k`` rows, reading goes on while the score stays the same, for up to ``max_extra`` rows
    more. One further row may be taken to see that the ties are over. Then the rows are ordered by
    score and by ``key``, which must be different for all rows and comparable, and cut. The answer
    is the same for every order that the source may choose among equal scores.

    ``rows`` should be lazy, such as a database cursor that fetches in small steps. Raises
    ``ValueError`` for a score that is NaN, a score that rises, two rows with the same score and
    key, and a negative ``k`` or ``max_extra``.
    """
    if k < 0 or max_extra < 0:
        raise ValueError("k and max_extra must not be negative")
    taken: list[tuple[float, T]] = []
    read = 0
    complete = True
    if k:
        for row in rows:
            read += 1
            value = score(row)
            if value != value:
                raise ValueError(f"row {read} has the score NaN, which has no place in an order")
            if taken and value > taken[-1][0]:
                raise ValueError(f"row {read} has a higher score than the one before it")
            if len(taken) >= k and value < taken[-1][0]:
                break
            if len(taken) >= k + max_extra:
                complete = False
                break
            taken.append((value, row))
    ordered = sorted(((-value, key(row), row) for value, row in taken), key=lambda entry: entry[:2])
    for one, other in pairwise(ordered):
        if one[:2] == other[:2]:
            raise ValueError(f"two rows have the score {-one[0]} and the key {one[1]!r}")
    best = ordered[:k]
    return StableTop([row for _, _, row in best], complete, read, -best[-1][0] if best else None)
