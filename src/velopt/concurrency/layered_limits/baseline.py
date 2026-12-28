"""The usual way: independent limiters one after the other, the one for everybody in front."""

from __future__ import annotations

import time
from collections.abc import Callable, Hashable, Mapping, Sequence
from threading import Lock

from velopt.concurrency.layered_limits.optimized import LimitDecision, LimitLayer


class WidestFirst:
    """Like a stack of middleware: each layer charges the calls that reach it and forgets them."""

    def __init__(
        self, layers: Sequence[LimitLayer], *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._layers = tuple(reversed(layers))
        self._clock = clock
        self._lock = Lock()
        self._buckets: dict[tuple[str, Hashable], tuple[float, float]] = {}

    def charge(
        self, keys: Mapping[str, Hashable] | None = None, *, cost: float = 1.0
    ) -> LimitDecision:
        keys = keys or {}
        with self._lock:
            now = self._clock()
            for layer in self._layers:
                place = layer.name, keys.get(layer.name)
                level, at = self._buckets.get(place, (layer.burst, now))
                level = min(layer.burst, level + (now - at) * layer.rate)
                if cost - level > 1e-9:
                    self._buckets[place] = level, now
                    return LimitDecision(False, layer.name, (cost - level) / layer.rate)
                self._buckets[place] = level - cost, now
        return LimitDecision(True)
