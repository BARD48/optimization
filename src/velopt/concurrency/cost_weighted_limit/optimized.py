"""An allowance counted in units of cost, with an optional reserved part for some classes.

A limit that counts requests gives a cheap read and an expensive export the same price, so it is
either too tight for the cheap ones or too loose for the expensive ones. Here each cost class has
a price in units. A class may also have units of its own, which others cannot spend. The server
decides the class from the route or the operation; never take it from the request.
"""

from __future__ import annotations

import math
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable, Mapping
from dataclasses import dataclass
from threading import Lock

_ROUNDING = 1e-9


@dataclass(frozen=True)
class Charge:
    """``units`` were taken if ``allowed``; else ``retry_after`` seconds until they could be."""

    allowed: bool
    cost_class: str
    units: float
    retry_after: float = 0.0


class WeightedAllowance:
    """``capacity`` units for each client, refilling evenly over ``period`` seconds.

    ``costs`` maps a class to its price; a class that is not listed pays the highest price and has
    no reserve. ``reserved`` sets aside units of the capacity for a class: it spends them first and
    the common rest after. Every price must fit into the common rest, so that any request can pass
    in the end. A refused request takes nothing. At most ``max_clients`` are remembered, the least
    recently seen is forgotten and starts full again. Thread-safe.
    """

    def __init__(
        self,
        costs: Mapping[str, float],
        *,
        capacity: float,
        period: float,
        reserved: Mapping[str, float] | None = None,
        max_clients: int = 100_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        reserved = dict(reserved or {})
        if not costs or not all(0 < cost < math.inf for cost in costs.values()):
            raise ValueError("costs must name at least one class, each with a positive price")
        if not (0 < capacity < math.inf and 0 < period < math.inf):
            raise ValueError("capacity and period must be positive numbers")
        if not reserved.keys() <= costs.keys() or not all(u >= 0 for u in reserved.values()):
            raise ValueError("reserved units must be 0 or more and belong to a listed class")
        common = capacity - sum(reserved.values())
        if max(costs.values()) > common + _ROUNDING:
            raise ValueError("the common part must be at least the highest price")
        if max_clients < 1:
            raise ValueError("max_clients must be at least 1")
        self._costs = dict(costs)
        self._dearest = max(costs.values())
        self._reserved = reserved
        self._common = common
        self._period = period
        self._max_clients = max_clients
        self._clock = clock
        self._lock = Lock()
        #: client -> [when, common units, units of each reserved class]
        self._clients: OrderedDict[Hashable, tuple[float, float, dict[str, float]]] = OrderedDict()

    def cost_of(self, cost_class: str) -> float:
        return self._costs.get(cost_class, self._dearest)

    def charge(self, client: Hashable, cost_class: str) -> Charge:
        """Take the price of one request of ``cost_class`` from the client's allowance."""
        price = self.cost_of(cost_class)
        with self._lock:
            now = self._clock()
            common, own = self._state(client, now)
            size = self._reserved.get(cost_class, 0.0)
            held = own.get(cost_class, 0.0)
            if held + common + _ROUNDING >= price:
                from_own = min(held, price)
                if size:
                    own[cost_class] = held - from_own
                common = max(0.0, common - (price - from_own))
                self._clients[client] = (now, common, own)
                return Charge(True, cost_class, price)
            self._clients[client] = (now, common, own)
            return Charge(False, cost_class, price, self._wait(price, held, size, common))

    def _state(self, client: Hashable, now: float) -> tuple[float, dict[str, float]]:
        found = self._clients.get(client)
        if found is None:
            if len(self._clients) >= self._max_clients:
                self._clients.popitem(last=False)
            return self._common, dict(self._reserved)
        self._clients.move_to_end(client)
        then, common, own = found
        share = max(0.0, now - then) / self._period
        common = min(self._common, common + share * self._common)
        return common, {
            name: min(size, own[name] + share * size) for name, size in self._reserved.items()
        }

    def _wait(self, price: float, own: float, own_size: float, common: float) -> float:
        """Seconds until the class's own units and the common ones together reach the price."""
        missing = price - own - common
        own_rate, common_rate = own_size / self._period, self._common / self._period
        own_full = (own_size - own) / own_rate if own_rate else 0.0
        common_full = (self._common - common) / common_rate
        first = min(own_full or math.inf, common_full or math.inf)
        both = own_rate * (own < own_size) + common_rate * (common < self._common)
        if missing <= both * first:
            return missing / both
        left = missing - both * first
        rest = common_rate if own_full <= common_full else own_rate
        return first + left / rest
