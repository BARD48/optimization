"""Compute what a system can serve at most from how long each request holds its scarce slots.

A pool of ten connections, two workers for a model: such slots limit a system, not its processors.
Latency at low load says little about that limit, because it contains everything that happens while
no slot is held, and its noise hides small gains. The time for which a slot is held is steadier
and it is what counts: ten slots, held for 50 ms by each request, cannot serve more than 200
requests a second, whatever else is done.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field


@dataclass
class HeldSlots:
    """One request: when it started, and for how many seconds it held a slot of each resource.

    Record a request with ``with request.holding("db"):`` around the time from *getting* the slot
    to giving it back; waiting for it does not belong there. Two slots of one resource held at the
    same time count twice.
    """

    started: float
    held: dict[str, float] = field(default_factory=dict)

    @contextmanager
    def holding(
        self, resource: str, *, clock: Callable[[], float] = time.perf_counter
    ) -> Iterator[None]:
        """Add the time of the block, also if it fails."""
        start = clock()
        try:
            yield
        finally:
            self.held[resource] = self.held.get(resource, 0.0) + clock() - start


@dataclass(frozen=True)
class SlotCapacity:
    """``per_second`` is the smallest of the ``ceilings``, that of the resource ``limiting``.

    ``held`` is the mean seconds a request holds each resource. Resources that no request held
    have no ceiling. ``per_second`` is ``None`` if nothing can be said; see ``reason``.
    """

    per_second: float | None
    limiting: str | None
    ceilings: Mapping[str, float]
    held: Mapping[str, float]
    requests: int
    reason: str = ""


def capacity_from_slots(
    requests: Iterable[HeldSlots],
    slots: Mapping[str, int],
    *,
    warmup: float = 0.0,
    min_requests: int = 30,
) -> SlotCapacity:
    """The most requests a second that ``slots`` allow, for the mix of requests that was recorded.

    ``slots`` is the number of slots of each resource. Requests that started in the first
    ``warmup`` seconds after the first one are left out. Every request belongs into the list, also
    one that held nothing: it lowers the mean.

    Raises ``ValueError`` for a resource without a number of slots, and for impossible figures.
    """
    if warmup < 0 or min_requests < 1:
        raise ValueError("warmup must not be negative, min_requests at least 1")
    if not all(count >= 1 for count in slots.values()):
        raise ValueError("a resource has at least one slot")
    recorded = list(requests)
    first = min((request.started for request in recorded), default=0.0)
    counted = [request for request in recorded if request.started >= first + warmup]
    sums: dict[str, float] = {}
    for request in counted:
        for resource, seconds in request.held.items():
            if resource not in slots:
                raise ValueError(f"the number of slots of {resource!r} is not given")
            if not 0 <= seconds < math.inf:
                raise ValueError(f"{resource!r} cannot be held for {seconds} seconds")
            sums[resource] = sums.get(resource, 0.0) + seconds
    if len(counted) < min_requests:
        reason = f"{len(counted)} requests after the warm-up, {min_requests} are needed"
        return SlotCapacity(None, None, {}, {}, len(counted), reason)
    held = {resource: total / len(counted) for resource, total in sums.items()}
    ceilings = {name: slots[name] / seconds for name, seconds in held.items() if seconds > 0}
    if not ceilings:
        reason = "no request held a slot: something else is the limit"
        return SlotCapacity(None, None, {}, held, len(counted), reason)
    limiting = min(ceilings, key=ceilings.__getitem__)
    return SlotCapacity(ceilings[limiting], limiting, ceilings, held, len(counted))
