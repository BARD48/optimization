"""The usual way: keep the time of the newest item and ask for what is newer."""

from __future__ import annotations

from collections.abc import Callable, Iterable

Key = str | int


class LastTimeCursor:
    """Hands out what is newer than the newest time seen so far, and keeps nothing else.

    An item whose time lies before that and which appears afterwards is never handed out.
    """

    def __init__(self, start: float | None = None) -> None:
        self.position = start

    def poll(
        self,
        fetch: Callable[[float | None], Iterable[tuple[Key, float]]],
        handle: Callable[[Key, float], None],
    ) -> None:
        """``fetch(since)`` returns the visible items with ``time >= since``, oldest first."""
        position = self.position
        for key, time in fetch(position):
            if self.position is None or time > self.position:
                handle(key, time)
                position = time
        self.position = position


class RememberEverything:
    """The safe but growing way: read the whole source each time and keep every id for ever."""

    def __init__(self) -> None:
        self.handled: set[tuple[Key, float]] = set()

    def poll(
        self,
        fetch: Callable[[float | None], Iterable[tuple[Key, float]]],
        handle: Callable[[Key, float], None],
    ) -> None:
        for item in fetch(None):
            if item not in self.handled:
                handle(*item)
                self.handled.add(item)
