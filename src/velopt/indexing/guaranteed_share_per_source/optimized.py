"""Merge several ranked lists into a short pool without silencing the lighter ones.

A weighted merge of ranks puts an entry at ``weight / (k + rank)``. With a small weight, even the
best entry of a source can lie below everything the heavier sources have to offer, so that source
is searched on every query and never contributes. Here the first ``floor`` entries of every source
are admitted for certain, and the rest of the pool is filled by weight as before.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Mapping, Sequence
from typing import NamedTuple, cast


class Pooled(NamedTuple):
    """``score`` is the best claim of the item: ``weight / (k + rank)`` of ``source``."""

    item: Hashable
    score: float
    source: str
    rank: int


def merge_with_floor(
    lists: Mapping[str, Sequence[Hashable]],
    *,
    weights: Mapping[str, float],
    size: int,
    floor: int = 1,
    k: float = 60.0,
) -> list[Pooled]:
    """At most ``size`` items, best first.

    ``lists`` maps a source to its items, best first. An item found more than once counts once,
    with its best claim. The first ``floor`` entries of every list are admitted whatever their
    score; ``floor=0`` is the plain weighted merge. Ties go to the source whose name sorts first,
    then to the better rank, so the order of the mappings does not matter.

    Raises ``ValueError`` when ``floor`` places for every source do not fit into ``size``, and for
    a missing, negative or non-finite weight.
    """
    _check(lists.keys(), weights, size, floor, k)
    best: dict[Hashable, Pooled] = {}
    certain: set[Hashable] = set()
    for source, items in lists.items():
        weight = weights[source]
        for rank, item in enumerate(items, 1):
            claim = Pooled(item, weight / (k + rank), source, rank)
            held = best.get(item)
            if held is None or _order(claim) < _order(held):
                best[item] = claim
            if rank <= floor:
                certain.add(item)
    ranked = sorted(best.values(), key=_order)
    free = size - len(certain)
    pool = []
    for claim in ranked:
        if claim.item in certain:
            pool.append(claim)
        elif free > 0:
            pool.append(claim)
            free -= 1
    return pool


def reachable_sources(
    lengths: Mapping[str, int],
    *,
    weights: Mapping[str, float],
    size: int,
    floor: int = 1,
    k: float = 60.0,
) -> frozenset[str]:
    """The sources that can put anything into the pool, given how long their lists are.

    It assumes lists that do not overlap, the hardest case for a light source: a source is
    reachable if its best entry is admitted. ``floor=0`` asks about the plain merge. Use it
    to check a configuration, with the usual
    list lengths, before queries pay for a source that cannot win.
    """
    _check(lengths.keys(), weights, size, floor, k)
    reachable = set()
    for source, length in lengths.items():
        if length < 1:
            continue
        mine = (-weights[source] / (k + 1), source, 1)
        better = sum(
            (-weights[other] / (k + rank), other, rank) < mine
            for other, count in lengths.items()
            if other != source
            for rank in range(1, min(count, size) + 1)
        )
        if floor > 0 or better < size:
            reachable.add(source)
    return frozenset(reachable)


def _order(claim: Pooled) -> tuple[float, str, int]:
    return -claim.score, claim.source, claim.rank


def _check(
    sources: Sequence[str] | object, weights: Mapping[str, float], size: int, floor: int, k: float
) -> None:
    names = list(cast("Iterable[str]", sources))  # anything else is refused here
    if size < 0 or floor < 0 or not k >= 0:
        raise ValueError("size, floor and k must not be negative")
    for name in names:
        weight = weights.get(name)
        if weight is None or not 0 <= weight < float("inf"):
            raise ValueError(f"source {name!r} needs a weight of at least 0")
    if floor * len(names) > size:
        raise ValueError(f"{len(names)} sources with {floor} certain places do not fit in {size}")
