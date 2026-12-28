"""Limits outgoing calls in total and for each dependency.

With one shared pool of slots, a dependency that hangs collects all of them sooner or later, and
calls to healthy ones wait for it although they have nothing to do with it. Here each dependency can
hold only its share, like water in one compartment of a ship.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Hashable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass


class TooManyDependencies(RuntimeError):
    """More dependencies are in use at once than allowed. A key is probably not one of a few."""


@dataclass
class _Compartment:
    slots: asyncio.Semaphore
    callers: int = 0
    running: int = 0


class Bulkheads:
    """At most ``total`` calls at once, and at most ``share`` of them to the same dependency.

    ``shares`` gives other numbers to single dependencies. While one dependency hangs, at least
    ``total`` minus its share is left for the others.

    A call takes the slot of its dependency first and the shared one second. In the other order, a
    call that waits for its dependency would hold a shared slot meanwhile: the very problem.
    Both lines are first come, first served. For one event loop; not thread-safe.
    """

    def __init__(
        self,
        total: int,
        *,
        share: int,
        shares: Mapping[Hashable, int] | None = None,
        max_dependencies: int = 100,
    ) -> None:
        self._shares = dict(shares or {})
        if any(not 1 <= number <= total for number in (share, *self._shares.values())):
            raise ValueError("every share must be from 1 to total")
        if max_dependencies < 1:
            raise ValueError("max_dependencies must be at least 1")
        self._share, self._max = share, max_dependencies
        self._shared = asyncio.Semaphore(total)
        self._compartments: dict[Hashable, _Compartment] = {}

    @property
    def running(self) -> int:
        """Calls that hold both slots."""
        return sum(compartment.running for compartment in self._compartments.values())

    def in_use(self) -> dict[Hashable, tuple[int, int]]:
        """For each dependency that is in use: the calls that run and those that wait."""
        return {
            dependency: (each.running, each.callers - each.running)
            for dependency, each in self._compartments.items()
        }

    @asynccontextmanager
    async def slot(
        self, dependency: Hashable, *, ready: Callable[[], Awaitable[object]] | None = None
    ) -> AsyncIterator[None]:
        """Hold a slot for one call to ``dependency`` in the block.

        ``ready()`` is awaited between the two slots: put the wait for the dependency's own quota
        there, so that it occupies the dependency's share and nobody else's. The wait has no limit;
        use ``asyncio.timeout`` around the block. However the block or the wait ends, by an error,
        a time limit or a cancellation, the slots are given back.

        Raises :class:`TooManyDependencies` if ``max_dependencies`` others are in use. Do not ask
        for a second slot inside the block: calls that hold one and wait for another can block each
        other for ever.
        """
        compartment = self._compartments.get(dependency)
        if compartment is None:
            if len(self._compartments) >= self._max:
                raise TooManyDependencies(f"{self._max} dependencies are in use already")
            slots = asyncio.Semaphore(self._shares.get(dependency, self._share))
            compartment = self._compartments[dependency] = _Compartment(slots)
        compartment.callers += 1
        try:
            async with compartment.slots:
                if ready is not None:
                    await ready()
                async with self._shared:
                    compartment.running += 1
                    try:
                        yield
                    finally:
                        compartment.running -= 1
        finally:
            compartment.callers -= 1
            if not compartment.callers:  # nobody holds or waits: nothing to remember
                del self._compartments[dependency]
