"""Follow a source by time without losing what arrives late or commits out of order.

"Everything newer than the last time" misses an item whose time was set before that moment and
which became visible after it. So each window starts a little earlier than the last one ended,
and the items handled inside that overlap are remembered by their id.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

Key = str | int


class CursorWindow:
    """One pass over the source. Made by :meth:`OverlapCursor.window`, for use inside its block."""

    def __init__(self, cursor: OverlapCursor, now: float | None) -> None:
        self._cursor = cursor
        self._now = now
        self._newest: float | None = None
        self._claimed: set[tuple[Key, float]] = set()
        self._over = False

    @property
    def since(self) -> float | None:
        """Ask the source for every item with ``time >= since``; ``None`` means all of them."""
        return self._cursor.since

    @property
    def unfinished(self) -> int:
        """Items claimed and not done. While there are any, the position will not move."""
        return len(self._claimed)

    def claim(self, key: Key, time: float) -> bool:
        """``True`` if this item has to be handled now. Call :meth:`done` when it has been.

        ``False`` if it was handled before, if it was already claimed in this window (the same
        item on two pages), or if it is older than the overlap reaches. A handled key that comes
        back with a later time is a new change and is claimed again.
        """
        if not math.isfinite(time):
            raise ValueError(f"{key!r}: the time of an item must be a finite number")
        cursor = self._cursor
        with cursor._lock:
            self._check()
            if cursor._since is not None and time < cursor._since:
                cursor.too_late += 1
                return False
            self._newest = time if self._newest is None else max(self._newest, time)
            handled = cursor._handled.get(key)
            if (handled is not None and handled >= time) or (key, time) in self._claimed:
                return False
            self._claimed.add((key, time))
            return True

    def done(self, key: Key, time: float) -> None:
        """Remember a claimed item as handled, also if the rest of the window fails later."""
        with self._cursor._lock:
            self._check()
            if (key, time) not in self._claimed:
                raise ValueError(f"{key!r} at {time} was not claimed in this window")
            self._claimed.remove((key, time))
            handled = self._cursor._handled
            handled[key] = max(time, handled.get(key, time))

    def _check(self) -> None:
        if self._over:
            raise RuntimeError("this window is over")


class OverlapCursor:
    """A position in a stream of items that carry an id and a time (any number: seconds, ticks).

    ``overlap`` is how much later than its own time an item may appear. Within it nothing is lost
    and nothing is handed out twice; an item that comes later than that is not handed out, and is
    counted in :attr:`too_late` if the source still shows it.

    The position is the newest time seen, never the clock of this machine. It moves only when a
    window ends without an error and with every claimed item done. Then ids older than the overlap
    are forgotten, because no later window asks for them.

    ``start`` skips everything before that time. ``state`` continues from :meth:`state`.
    ``claim`` and ``done`` may be called from several threads.
    """

    def __init__(
        self,
        overlap: float,
        *,
        start: float | None = None,
        state: Mapping[str, Any] | None = None,
    ) -> None:
        if not (math.isfinite(overlap) and overlap >= 0):
            raise ValueError("overlap must be zero or a positive number")
        if start is not None and state is not None:
            raise ValueError("give start or state, not both")
        self._overlap = overlap
        self._lock = threading.Lock()
        self._busy = False
        self._position = self._since = start
        self._handled: dict[Key, float] = {}
        self.too_late = 0
        if state is not None:
            try:
                self._position, self._since = state["position"], state["since"]
                self._handled = dict(state["handled"])
                self.too_late = int(state["too_late"])
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f"this is not the state of a cursor: {error!r}") from None

    @property
    def position(self) -> float | None:
        """The newest time up to which everything visible was handled."""
        return self._position

    @property
    def since(self) -> float | None:
        """Where the next window starts. It never moves back, not even with a longer overlap."""
        return self._since

    def __len__(self) -> int:
        """How many handled ids are remembered."""
        return len(self._handled)

    def state(self) -> dict[str, Any]:
        """Everything needed to go on after a restart, as plain JSON types."""
        with self._lock:
            return {
                "position": self._position,
                "since": self._since,
                "handled": [[key, time] for key, time in self._handled.items()],
                "too_late": self.too_late,
            }

    @contextmanager
    def window(self, now: float | None = None) -> Iterator[CursorWindow]:
        """Open the next window; one at a time, else ``RuntimeError``.

        After an error the position stays, and the items done so far stay remembered. ``now``
        keeps an item that is dated in the future from dragging the position past it.
        """
        with self._lock:
            if self._busy:
                raise RuntimeError("the last window of this cursor is still open")
            self._busy = True
        window = CursorWindow(self, now)
        try:
            yield window
            with self._lock:
                self._advance(window)
        finally:
            window._over = True
            self._busy = False

    def _advance(self, window: CursorWindow) -> None:
        newest = window._newest
        if newest is None or window._claimed:
            return
        if window._now is not None:
            newest = min(newest, window._now)
        if self._position is not None:
            newest = max(newest, self._position)
        self._position = newest
        since = newest - self._overlap
        self._since = since if self._since is None else max(since, self._since)
        self._handled = {k: time for k, time in self._handled.items() if time >= self._since}
