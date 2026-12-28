"""Find out from a log what a cache could save at best, before anybody builds it.

A cache can only answer what was asked before. The share of repeats in a log is therefore a ceiling
for its hit ratio, and it depends on what counts as a repeat: for everybody or for each user, within
an hour or for ever. How many entries are needed follows from the distance between repeats: a
cache of n entries that drops the least recently used one hits exactly when fewer than n other
keys were used in between (Mattson et al., 1970). One pass over the log answers for all sizes.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Collection, Hashable, Iterable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class CacheCeiling:
    """``hits`` maps a number of entries to the hits of such a cache; ``None`` is no limit."""

    requests: int
    distinct: int
    hits: Mapping[int | None, int]

    def share(self, size: int | None = None) -> float | None:
        """The hit ratio with ``size`` entries, or ``None`` for an empty log."""
        return self.hits[size] / self.requests if self.requests else None


def cache_ceiling(
    keys: Iterable[Hashable],
    *,
    sizes: Collection[int] = (),
    times: Iterable[float] | None = None,
    lifetime: float | None = None,
) -> CacheCeiling:
    """Count the hits that caches without and with a limit would have had on this log.

    ``keys`` are the keys of the requests in order. Whatever may not share an answer belongs into
    the key: ``(user, question)`` instead of ``question``. With ``lifetime``, an entry can be used
    for that many seconds after it was stored, and ``times`` gives the moment of each request. An
    expired entry keeps its place until it is asked for again or pushed out.

    Raises ``ValueError`` for sizes below 1, a lifetime that is not positive or has no times,
    times that go backwards, and a different number of keys and times.
    """
    limits = sorted(set(sizes))
    if limits and limits[0] < 1:
        raise ValueError("a cache has at least one entry")
    if lifetime is not None and (not lifetime > 0 or times is None):
        raise ValueError("lifetime must be above 0 and needs times")
    hits: dict[int | None, int] = dict.fromkeys((*limits, None), 0)
    stored: dict[int | None, dict[Hashable, float]] = {size: {} for size in hits}
    last_use: dict[Hashable, int] = {}
    in_order: list[int] = []  # the last use of every key, oldest first
    asked, now = list(keys), 0.0
    moments = None if times is None else list(times)
    if moments is not None and len(moments) != len(asked):
        raise ValueError(f"{len(asked)} keys and {len(moments)} times")
    for number, key in enumerate(asked):
        if moments is not None:
            if number and moments[number] < now:
                raise ValueError("times must not go backwards")
            now = moments[number]
        before = last_use.get(key)
        needed = 0
        if before is not None and limits:
            at = bisect_left(in_order, before)
            needed = len(in_order) - at  # the entry's place from the most recent one
            del in_order[at]
        if limits:
            in_order.append(number)
        last_use[key] = number
        for size in hits:
            fits = before is not None and (size is None or needed <= size)
            if fits and (lifetime is None or now - stored[size][key] <= lifetime):
                hits[size] += 1
            elif lifetime is not None:
                stored[size][key] = now
    return CacheCeiling(len(asked), len(last_use), hits)


def break_even(
    *, compute: float, lookup: float, check: float = 0.0, store: float = 0.0
) -> float | None:
    """The hit ratio from which on a cache saves anything; ``None`` if it never does.

    ``compute`` is what an answer costs without a cache. With one, every request pays ``lookup``,
    a hit also ``check`` (is the entry still valid?), and a miss ``compute`` and ``store``. All
    four in the same unit.
    """
    if min(compute, lookup, check, store) < 0:
        raise ValueError("costs must not be negative")
    saved = compute + store - check  # by turning one miss into a hit
    if saved <= 0:
        return None
    ratio = (lookup + store) / saved
    return ratio if ratio < 1 else None
