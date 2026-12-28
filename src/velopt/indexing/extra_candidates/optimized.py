"""A second wording of a query adds one cheap list of candidates, and only if it has more to say.

A query is often rewritten before the search: shortened, translated, cleaned. What the rewriting
lost can be looked up with the original wording, in one source, inside the same fusion.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Hashable, Iterable, Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

C = TypeVar("C", bound=Hashable)

_WORD = re.compile(r"\w+")


@dataclass(frozen=True)
class FusedHits(Generic[C]):
    """``candidates`` in the order of the fusion. ``lost`` are the words that called for more."""

    candidates: list[C]
    extra_used: bool
    lost: tuple[str, ...]


def lost_words(other: str, wording: str, *, ignore: Collection[str] = ()) -> tuple[str, ...]:
    """The words of ``other`` that ``wording`` does not have, without upper case and repeats.

    ``ignore`` holds the words without content, in lower case, such as "the" and "please".
    """
    present = {word.casefold() for word in _WORD.findall(wording)}
    words = dict.fromkeys(word.casefold() for word in _WORD.findall(other))
    return tuple(word for word in words if word not in present and word not in ignore)


def _fuse(lists: Iterable[Iterable[C]], constant: int) -> list[C]:
    """Reciprocal rank fusion: each list gives 1 / (constant + rank) to its candidates."""
    scores: dict[C, float] = {}
    for found in lists:
        for rank, candidate in enumerate(dict.fromkeys(found), 1):
            scores[candidate] = scores.get(candidate, 0.0) + 1 / (constant + rank)
    # sorted is stable, and the dictionary has the order of first appearance.
    return sorted(scores, key=scores.__getitem__, reverse=True)


def fused_search(
    wording: str,
    sources: Sequence[Callable[[str], Iterable[C]]],
    *,
    other: str | None = None,
    extra: Callable[[str], Iterable[C]] | None = None,
    ignore: Collection[str] = (),
    keep: int = 10,
    limit: int = 30,
    constant: int = 60,
) -> FusedHits[C]:
    """Up to ``limit`` candidates, each source asked once with ``wording`` and the ranks fused.

    ``extra`` is asked once more, with ``other``, under one condition: ``other`` has a word that is
    neither in ``wording`` nor in ``ignore``. Its list then takes part in the fusion like the
    others. Two groups are in the result in any case: the best ``keep`` candidates without the
    extra list, and the first ``keep`` of the extra list as far as there is room for them. The
    other places go to the best of the fusion.

    A source returns candidates, best first; repeats within a list are dropped. Equal fused scores
    are ordered by first appearance, in the order of ``sources``, so equal lists give equal
    results. ``ValueError`` unless 0 <= ``keep`` <= ``limit`` and ``constant`` >= 0. Exceptions of
    the sources are passed on. No state is kept.
    """
    if not 0 <= keep <= limit:
        raise ValueError("0 <= keep <= limit is needed")
    if constant < 0:
        raise ValueError("constant must not be negative")
    lists = [list(source(wording)) for source in sources]
    first = _fuse(lists, constant)
    lost = lost_words(other, wording, ignore=ignore) if other is not None else ()
    if extra is None or other is None or not lost:
        return FusedHits(first[:limit], False, lost)
    more = list(dict.fromkeys(extra(other)))
    fused = _fuse([*lists, more], constant)
    certain = {*first[:keep], *more[: min(keep, limit - keep)]}
    free = limit - len(certain)
    chosen = []
    for candidate in fused:
        if candidate in certain:
            chosen.append(candidate)
        elif free:
            chosen.append(candidate)
            free -= 1
    return FusedHits(chosen, True, lost)
