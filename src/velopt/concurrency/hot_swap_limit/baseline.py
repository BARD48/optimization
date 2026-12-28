"""The usual way: a semaphore made at the start. A new limit is read at the next start."""

from __future__ import annotations

import asyncio


class FixedLimit:
    """``resize`` only notes the wish, as editing a configuration file does."""

    def __init__(self, limit: int) -> None:
        self.limit = self.after_restart = limit
        self._places = asyncio.Semaphore(limit)

    def resize(self, limit: int) -> None:
        self.after_restart = limit

    async def __aenter__(self) -> None:
        await self._places.acquire()

    async def __aexit__(self, *_: object) -> None:
        self._places.release()
