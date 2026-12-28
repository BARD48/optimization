"""The usual way: everybody is let in."""

from __future__ import annotations

from typing import Self


class OpenPlace:
    position = 0
    estimate = 0.0

    def __init__(self, door: OpenDoor) -> None:
        self._door = door

    async def __aenter__(self) -> Self:
        self._door.running += 1
        return self

    async def __aexit__(self, *_: object) -> None:
        self._door.running -= 1


class OpenDoor:
    """The same methods as the waiting room, with nobody waiting and nobody refused."""

    def __init__(self) -> None:
        self.running = 0

    def enter(self, *, start_within: float | None = None) -> OpenPlace:
        return OpenPlace(self)
