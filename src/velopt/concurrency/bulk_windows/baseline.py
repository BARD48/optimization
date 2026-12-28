"""The usual way: bulk work starts whenever there is some."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime


class AlwaysOpen:
    """The same questions, answered without looking at the clock on the wall."""

    def __init__(self, clock: Callable[[], datetime]) -> None:
        self._clock = clock

    def is_open(self) -> bool:
        return True

    def next_opening(self) -> datetime:
        return self._clock()
