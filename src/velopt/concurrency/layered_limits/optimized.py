"""Rate limits in layers: a user, a customer, everybody.

If the wide limit is asked first, each call of a flood takes a piece of it before the flood's own
narrow limit refuses the call, and everybody else is refused with it. Here a wide limit is charged
only for calls that all narrower ones let pass, and a call that is refused in the end costs nothing.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import dataclass
from threading import Lock

_ROUNDING = 1e-9


@dataclass(frozen=True)
class LimitLayer:
    """At most ``burst`` calls at once and ``rate`` calls a second for each key of this layer."""

    name: str
    rate: float
    burst: float

    def __post_init__(self) -> None:
        if not (0 < self.rate < float("inf") and 0 < self.burst < float("inf")):
            raise ValueError(f"layer {self.name!r}: rate and burst must be positive numbers")


@dataclass(frozen=True)
class LimitDecision:
    """``refused_by`` names the layer that refused, ``retry_after`` the seconds until it has room.

    A wider layer may still refuse after that time. For an allowed call they are ``None`` and 0.
    """

    allowed: bool
    refused_by: str | None = None
    retry_after: float = 0.0


@dataclass
class _Bucket:
    level: float
    at: float


class LimitChain:
    """Layers in order, the narrowest first. All of them must let a call pass.

    Every layer has a bucket for each key it is given: a user, a customer, or no key for the limit
    that everybody shares. At most ``max_keys`` buckets are kept for each layer; the one that was
    not used for the longest time is forgotten first, and its key starts again with a full bucket.
    Thread-safe; it never blocks for long, so an event loop may call it as well.
    """

    def __init__(
        self,
        layers: Sequence[LimitLayer],
        *,
        max_keys: int = 100_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        names = {layer.name for layer in layers}
        if not layers or len(names) != len(layers):
            raise ValueError("at least one layer, each with a name of its own")
        if max_keys < 1:
            raise ValueError("max_keys must be at least 1")
        self._layers = tuple(layers)
        self._names = names
        self._most_cost = min(layer.burst for layer in layers)
        self._max_keys = max_keys
        self._clock = clock
        self._lock = Lock()
        self._buckets: tuple[OrderedDict[Hashable, _Bucket], ...] = tuple(
            OrderedDict() for _ in layers
        )

    def charge(
        self, keys: Mapping[str, Hashable] | None = None, *, cost: float = 1.0
    ) -> LimitDecision:
        """Charge every layer for one call, or none of them.

        ``keys`` gives the key for each layer by its name; a layer that is not mentioned has one
        bucket for all. Raises ``ValueError`` for a name that is no layer, and for a ``cost`` that
        is not positive or larger than the smallest ``burst``, as such a call could never pass.
        """
        keys = keys or {}
        if not keys.keys() <= self._names:
            raise ValueError(f"no such layer: {sorted(keys.keys() - self._names)}")
        if not 0 < cost <= self._most_cost:
            raise ValueError(f"cost must be above 0 and at most {self._most_cost}, not {cost}")
        charged: list[_Bucket] = []
        with self._lock:
            now = self._clock()
            for layer, buckets in zip(self._layers, self._buckets, strict=True):
                bucket = self._bucket(layer, buckets, keys.get(layer.name), now)
                missing = cost - bucket.level
                if missing > _ROUNDING:
                    for narrower in charged:
                        narrower.level += cost
                    return LimitDecision(False, layer.name, missing / layer.rate)
                bucket.level -= cost
                charged.append(bucket)
        return LimitDecision(True)

    def _bucket(
        self,
        layer: LimitLayer,
        buckets: OrderedDict[Hashable, _Bucket],
        key: Hashable,
        now: float,
    ) -> _Bucket:
        """The bucket of a key, filled up for the time since it was last looked at."""
        bucket = buckets.get(key)
        if bucket is None:
            if len(buckets) >= self._max_keys:
                buckets.popitem(last=False)
            bucket = buckets[key] = _Bucket(layer.burst, now)
            return bucket
        buckets.move_to_end(key)
        passed = max(0.0, now - bucket.at)
        bucket.level = min(layer.burst, bucket.level + passed * layer.rate)
        bucket.at = now
        return bucket
