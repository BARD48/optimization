"""The usual way: every request counts as one, whatever it costs to serve."""

from __future__ import annotations

import time
from collections.abc import Callable, Hashable

from velopt.concurrency.cost_weighted_limit.optimized import Charge


class RequestCounter:
    """``limit`` requests for each client in ``period`` seconds, refilling evenly."""

    def __init__(
        self, limit: int, period: float, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._limit = limit
        self._period = period
        self._clock = clock
        self._clients: dict[Hashable, tuple[float, float]] = {}

    def charge(self, client: Hashable, cost_class: str) -> Charge:
        now = self._clock()
        then, level = self._clients.get(client, (now, float(self._limit)))
        level = min(self._limit, level + (now - then) * self._limit / self._period)
        if level + 1e-9 >= 1:
            self._clients[client] = (now, level - 1)
            return Charge(True, cost_class, 1)
        self._clients[client] = (now, level)
        return Charge(False, cost_class, 1, (1 - level) * self._period / self._limit)
