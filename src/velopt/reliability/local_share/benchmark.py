"""Four instances share a limit of ten. In the middle, the store is gone for a while."""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.local_share.baseline import StoreOnlyLimiter
from velopt.reliability.local_share.optimized import (
    SharedLimiter,
    SqliteLeases,
    StoreUnavailable,
)

LIMIT, INSTANCES, WANTED = 10, 4, 4
Limiter = StoreOnlyLimiter | SharedLimiter


class Breakable:
    """A store that can be switched off."""

    def __init__(self, store: SqliteLeases) -> None:
        self._store, self.down = store, False

    def _reached(self) -> SqliteLeases:
        if self.down:
            raise StoreUnavailable("switched off")
        return self._store

    def take(self, name: str, lease: str, limit: int, seconds: float) -> bool:
        return self._reached().take(name, lease, limit, seconds)

    def renew(self, name: str, lease: str, seconds: float) -> bool:
        return self._reached().renew(name, lease, seconds)

    def enter(self, name: str, leases: Collection[str], seconds: float) -> None:
        self._reached().enter(name, leases, seconds)

    def drop(self, name: str, lease: str) -> None:
        self._reached().drop(name, lease)


@dataclass(frozen=True)
class Granted:
    """Permits in use at the same time, for each step with and without the store."""

    reachable: list[int]
    outage: list[int]


def _simulate(
    make: Callable[[Breakable, int, Callable[[], float]], Limiter],
) -> Callable[..., Granted]:
    def run(steps: int) -> Granted:
        now = 0.0
        granted = Granted([], [])
        with tempfile.TemporaryDirectory() as folder:
            leases = SqliteLeases(Path(folder) / "leases.db")
            store = Breakable(leases)
            limiters = [make(store, number, lambda: now) for number in range(INSTANCES)]
            for step in range(steps):
                now += 10.0
                store.down = steps // 3 <= step < 2 * steps // 3
                held = [
                    (limiter, lease)
                    for _ in range(WANTED)
                    for limiter in limiters
                    if (lease := limiter.acquire())
                ]
                (granted.outage if store.down else granted.reachable).append(len(held))
                for limiter, lease in held:
                    limiter.release(lease)
            leases.close()
        return granted

    return run


def _wait(store: Breakable, number: int, clock: Callable[[], float]) -> Limiter:
    return StoreOnlyLimiter(store, "work", limit=LIMIT)


def _free(store: Breakable, number: int, clock: Callable[[], float]) -> Limiter:
    return StoreOnlyLimiter(store, "work", limit=LIMIT, open_when_down=True)


def _share(store: Breakable, number: int, clock: Callable[[], float]) -> Limiter:
    return SharedLimiter(
        store, "work", limit=LIMIT, instance=number, instances=INSTANCES, clock=clock
    )


SUITE = Suite(
    technique="reliability.local_share",
    variants=(
        Variant("store only, all wait", _simulate(_wait)),
        Variant("store only, no limit", _simulate(_free)),
        Variant("local share", _simulate(_share)),
    ),
    datasets={"small": lambda: 3, "medium": lambda: 9, "large": lambda: 30},
    equivalent=lambda a, b: a.reachable == b.reachable,
    observe=lambda granted: {
        "limit": LIMIT,
        "at_once_with_store": max(granted.reachable),
        "at_once_without": max(granted.outage),
    },
    time_is_secondary=True,
    notes="while the store is there, all must grant the same; the time is that of SQLite",
)
