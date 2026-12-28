"""The usual way: one weighted merge of ranks, cut at the pool size."""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence


def weighted_merge(
    lists: Mapping[str, Sequence[Hashable]],
    *,
    weights: Mapping[str, float],
    size: int,
    k: float = 60.0,
) -> list[tuple[Hashable, float, str, int]]:
    best: dict[Hashable, tuple[float, str, int]] = {}
    for source, items in lists.items():
        for rank, item in enumerate(items, 1):
            claim = (-weights[source] / (k + rank), source, rank)
            if item not in best or claim < best[item]:
                best[item] = claim
    ranked = sorted(best.items(), key=lambda entry: entry[1])[:size]
    return [(item, -score, source, rank) for item, (score, source, rank) in ranked]
