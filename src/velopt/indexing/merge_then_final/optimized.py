"""One costly final stage for a request made of several parts, instead of one for each part."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

P = TypeVar("P")
C = TypeVar("C", bound=Hashable)


@dataclass(frozen=True)
class CombinedHits(Generic[C]):
    """``hits`` are (candidate, final score), best first."""

    hits: list[tuple[C, float]]
    scored: int  #: candidates that reached the final stage
    left_out: int  #: candidates that were found and did not, because of ``max_final``


def _merge(lists: Sequence[Sequence[C]], limit: int, per_part: int) -> list[C]:
    """The first ``limit`` different candidates: the best of each part, then rank by rank."""
    chosen: dict[C, None] = {}
    for depth in (per_part, max(map(len, lists), default=0)):
        for rank in range(depth):
            for found in lists:
                if len(chosen) == limit:
                    return list(chosen)
                if rank < len(found):
                    chosen.setdefault(found[rank])
    return list(chosen)


def search_parts(
    parts: Iterable[P],
    gather: Callable[[P], Iterable[C]],
    final: Callable[[Sequence[C]], Sequence[float]],
    k: int,
    *,
    max_final: int | None = None,
    per_part: int = 1,
) -> CombinedHits[C]:
    """Gather candidates for every part, merge them, and score them together once.

    ``gather(part)`` is the cheap stage and returns candidates, best first. ``final(candidates)``
    is the costly one; it judges candidates for the whole request and returns a score for each. It
    is called once, with every candidate once, or not at all if nothing was found. The best ``k``
    are returned; equal scores stay in the order of merging.

    With ``max_final``, no more candidates than that are scored: at least the first ``per_part`` of
    each part, so that a part with many good candidates cannot crowd out another, and then the
    rest rank by rank. ``ValueError`` if ``max_final`` has no room for that minimum, or if the
    scores are NaN or do not fit the candidates. Exceptions of both stages are passed on.
    """
    lists = [list(gather(part)) for part in parts]
    if k < 0 or per_part < 1:
        raise ValueError("k must not be negative and per_part must be at least 1")
    if max_final is not None and max_final < per_part * len(lists):
        raise ValueError(f"max_final={max_final} has no room for {per_part} of {len(lists)} parts")
    different = len({candidate for found in lists for candidate in found})
    candidates = _merge(lists, different if max_final is None else max_final, per_part)
    if not candidates or k == 0:
        return CombinedHits([], 0, different)
    scores = final(candidates)
    if len(scores) != len(candidates):
        raise ValueError(f"final returned {len(scores)} scores for {len(candidates)} candidates")
    if any(score != score for score in scores):
        raise ValueError("final returned NaN, which has no place in an order")
    hits = sorted(zip(candidates, scores, strict=True), key=lambda hit: -hit[1])
    return CombinedHits(hits[:k], len(candidates), different - len(candidates))
