"""Say who uses the resources of a system that has nothing to do.

A total over an idle hour shows that something is used and not by whom. Here the counters of all
owners (processes, containers, database roles) are read at both ends of an idle window. Work that
comes back on a timer, such as a health check, is priced on its own: many runs of it, minus as many
runs of an empty one, times how often it happens. What is left between the sum of the parts and the
total is stated as unexplained, so that nobody takes the list for the whole truth.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class PeriodicProbe:
    """Something that ``run`` does once and the system does every ``every`` seconds.

    ``owner`` is the counter that already contains its use. Leave it ``None`` if no counter does.
    """

    run: Callable[[], object]
    every: float
    owner: str | None = None


@dataclass(frozen=True)
class IdleAttribution:
    """Use per second, in the unit of the counters.

    ``owners`` is what each counter grew by, ``probes`` the price of the periodic work. Negative
    ``unexplained`` means that owners overlap and something was counted twice. ``resets`` names
    counters that started over during the window: their use is at least what is shown. ``gone``
    names those that could not be read at the end.
    """

    seconds: float
    total: float
    owners: Mapping[str, float]
    probes: Mapping[str, float]
    unexplained: float
    resets: tuple[str, ...] = ()
    gone: tuple[str, ...] = ()
    _inside: Mapping[str, str] = field(default_factory=dict, repr=False)

    def rest_of(self, owner: str) -> float:
        """The owner's use without the periodic work that belongs to it."""
        priced = sum(self.probes[name] for name, whose in self._inside.items() if whose == owner)
        return self.owners[owner] - priced


def _price(run: Callable[[], object], total: Callable[[], float], repeats: int) -> float:
    before = total()
    for _ in range(repeats):
        run()
    return (total() - before) / repeats


def attribute_idle(
    read: Callable[[], Mapping[str, float]],
    total: Callable[[], float],
    *,
    window: float = 60.0,
    probes: Mapping[str, PeriodicProbe] | None = None,
    empty: Callable[[], object] = lambda: None,
    repeats: int = 50,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], object] = time.sleep,
) -> IdleAttribution:
    """Watch an idle system for ``window`` seconds and split its use between the owners.

    ``read`` returns one growing counter for each owner, ``total`` the one of the whole system, in
    the same unit. Each probe runs ``repeats`` times after the window and is priced by the growth
    of the total, minus the growth over as many calls of ``empty``: pass there what the way of
    calling costs without the work, such as a request that is refused at once.

    A counter that is new at the end counts from zero. Errors of all functions are passed on.
    Raises ``ValueError`` if the total goes backwards, or for a probe with an unknown owner.
    """
    probes = probes or {}
    if not window > 0 or repeats < 1 or any(not probe.every > 0 for probe in probes.values()):
        raise ValueError("window and every must be above 0, repeats at least 1")
    first, first_total, start = read(), total(), clock()
    sleep(window)
    last, last_total, seconds = read(), total(), clock() - start
    if last_total < first_total:
        raise ValueError("the total started over during the window: watch again")
    for name, probe in probes.items():
        if probe.owner is not None and probe.owner not in last:
            raise ValueError(f"{name}: there is no counter for the owner {probe.owner}")

    owners, resets = {}, []
    for name, value in last.items():
        grown = value - first.get(name, 0.0)
        if grown < 0:
            grown = value
            resets.append(name)
        owners[name] = grown / seconds
    nothing = _price(empty, total, repeats) if probes else 0.0
    prices = {
        name: (_price(probe.run, total, repeats) - nothing) / probe.every
        for name, probe in probes.items()
    }
    rate = (last_total - first_total) / seconds
    apart = sum(prices[name] for name, probe in probes.items() if probe.owner is None)
    return IdleAttribution(
        seconds=seconds,
        total=rate,
        owners=owners,
        probes=prices,
        unexplained=rate - sum(owners.values()) - apart,
        resets=tuple(resets),
        gone=tuple(name for name in first if name not in last),
        _inside={name: probe.owner for name, probe in probes.items() if probe.owner is not None},
    )
