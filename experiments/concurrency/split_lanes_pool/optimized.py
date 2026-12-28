"""Divide the places of a pool among classes of work, for good."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager


class SplitLanes:
    """``async with lanes.place("reports"):`` waits for a place in that lane only.

    A lane never lends a free place to another, so a class of work can fill its own lane but not
    those of the others. Within a lane tasks enter in order of arrival. For one event loop; it is
    not thread-safe.
    """

    def __init__(self, places: Mapping[str, int]) -> None:
        """``places``: how many tasks of each class may run at a time."""
        if not places or min(places.values()) < 1:
            raise ValueError("every lane needs at least one place")
        self._lanes = {name: asyncio.Semaphore(count) for name, count in places.items()}

    @asynccontextmanager
    async def place(self, lane: str) -> AsyncIterator[None]:
        """Wait for a place in ``lane``. ``ValueError`` if there is no such lane."""
        if lane not in self._lanes:
            raise ValueError(f"no lane {lane!r}; there are {', '.join(self._lanes)}")
        async with self._lanes[lane]:
            yield
