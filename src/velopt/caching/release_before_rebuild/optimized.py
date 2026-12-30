"""Rebuild a large object without holding the old and the new one at the same time.

"Build, then swap" needs memory for two. Once the old object has expired nobody may use it any
more, so there is no reason to keep it during the build: drop it first, then build.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Hashable
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class _Slot(Generic[V]):
    def __init__(self) -> None:
        self.lock = threading.Lock()  # held while this key is built
        self.held: tuple[V, float] | None = None  # the object and its deadline


class ExclusiveSnapshot(Generic[K, V]):
    """One object per key, built by ``build(key)`` and used for at most ``max_age`` seconds.

    When it has expired, the cache lets go of it **before** ``build`` runs. Its memory is free by
    then, unless a reader that got it earlier still holds it (such a reader keeps a complete, valid
    object) or it is part of a reference cycle, which only the garbage collector frees.

    One thread builds a key and the others wait for it; different keys are built side by side. If
    ``build`` raises, the caller gets the exception, nothing is kept, and the next caller tries
    again. Thread-safe. ``build`` must not ask this object for the same key.
    """

    def __init__(
        self,
        build: Callable[[K], V],
        *,
        max_age: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not max_age > 0:
            raise ValueError("max_age must be above 0")
        self._build = build
        self._max_age = max_age
        self._clock = clock
        self._slots: dict[K, _Slot[V]] = {}

    def get(self, key: K) -> V:
        """The current object of ``key``; built now if there is none or it has expired."""
        slot = self._slots.get(key)
        if slot is None:
            slot = self._slots.setdefault(key, _Slot())  # one step, so all threads get one slot
        held = slot.held
        if held is not None and self._clock() < held[1]:
            return held[0]
        # This variable would keep the old object alive while another thread builds the new one.
        held = None
        with slot.lock:
            held = slot.held
            if held is not None and self._clock() < held[1]:
                return held[0]
            slot.held = held = None
            began = self._clock()
            value = self._build(key)
            slot.held = (value, began + self._max_age)
            return value

    def drop(self, key: K) -> None:
        """Let go of the object of ``key``. If it is being built, wait, then drop the result."""
        slot = self._slots.get(key)
        if slot is not None:
            with slot.lock:
                slot.held = None

    def drop_expired(self) -> int:
        """Let go of expired objects that nobody asked for since; returns how many there were."""
        dropped = 0
        for slot in list(self._slots.values()):
            # A slot whose lock is taken is being built, so it holds nothing.
            if slot.lock.acquire(blocking=False):
                try:
                    if slot.held is not None and self._clock() >= slot.held[1]:
                        slot.held = None
                        dropped += 1
                finally:
                    slot.lock.release()
        return dropped
