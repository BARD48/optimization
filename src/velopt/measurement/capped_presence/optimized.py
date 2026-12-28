"""Count different active users in bounded memory, without remembering any of them.

A set of user names answers "how many were here in the last five minutes", and is a list of people
that grows with every visitor. For a count it is enough to recognise somebody who comes again. A
keyed digest does that, a key that is thrown away soon after makes it worthless later, and a cap
keeps the memory in bounds: above it the answer is "at least that many".
"""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import blake2b

_DIGEST_BYTES = 16


@dataclass(frozen=True)
class Presence:
    """``count`` different users were seen in the last ``covers`` seconds.

    If ``exact`` is false the counter was full, and there were more than ``count``.
    """

    count: int
    exact: bool
    covers: float

    def __str__(self) -> str:
        return f"{self.count}" if self.exact else f"at least {self.count}"


class _Era:
    """The digests since ``start``, made with a key of their own."""

    __slots__ = ("digests", "full", "key", "start")

    def __init__(self, start: float) -> None:
        self.start, self.key = start, secrets.token_bytes(32)
        self.digests: set[bytes] = set()
        self.full = False

    def add(self, identity: bytes, cap: int) -> None:
        digest = blake2b(identity, digest_size=_DIGEST_BYTES, key=self.key).digest()
        if digest not in self.digests:
            if len(self.digests) < cap:
                self.digests.add(digest)
            else:
                self.full = True


class PresenceCounter:
    """Counts the different identities seen in the last ``window`` seconds, or up to twice that.

    Two sets are filled side by side, the younger one started ``window`` seconds after the other.
    The answer comes from the older one, so it never drops to zero because a window has just
    begun. When the older one is two windows old it is dropped with its key, and a new one begins.

    No identity is stored, and no digest outlives two windows (it is dropped at the next use).
    At most ``cap`` digests are kept in each set. Safe for threads. ``clock`` counts seconds.
    """

    def __init__(
        self,
        window: float = 300.0,
        *,
        cap: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not window > 0 or cap < 1:
            raise ValueError("window must be above 0 and cap at least 1")
        self._window, self._cap, self._clock = window, cap, clock
        self._lock = threading.Lock()
        self._older = self._younger = _Era(clock())

    def seen(self, identity: str | bytes) -> None:
        """Somebody is active. Text and its UTF-8 bytes are the same identity."""
        data = identity.encode("utf-8", "surrogatepass") if isinstance(identity, str) else identity
        with self._lock:
            self._turn()
            self._older.add(data, self._cap)
            if self._younger is not self._older:
                self._younger.add(data, self._cap)

    def presence(self) -> Presence:
        with self._lock:
            now = self._turn()
            older = self._older
            return Presence(len(older.digests), not older.full, now - older.start)

    def _turn(self) -> float:
        """Drop what is too old, and return the time."""
        now = self._clock()
        if now - self._younger.start >= 2 * self._window:
            # Every visit comes through here, so there was none for more than a window.
            self._older, self._younger = _Era(now - self._window), _Era(now)
        elif now - self._younger.start >= self._window:
            self._older, self._younger = self._younger, _Era(self._younger.start + self._window)
        return now
