"""Decide which results may enter a shared cache: those that several people have asked for.

What one person asks a hundred times is not popular, and it may be nobody else's business. A key is
let in only after a number of different callers wanted it within a period of time. Who they were is
remembered as digests that mean nothing outside this object.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from hashlib import blake2b

_SIZE = 16


class AdmitAfterDistinct:
    """``admit(key, caller)`` becomes true when ``needed`` callers asked within ``window`` seconds.

    ``caller`` must be an identity that was checked, such as the id of a signed-in account. A name,
    an address or a header that anybody can choose lets one person appear as many. ``None`` stands
    for an unknown caller and is never counted.

    At most ``max_keys`` keys with at most ``needed`` callers each are remembered. If there are
    more, a key with the fewest callers goes first, the oldest of them, so a flood of new keys does
    not push out the ones that are nearly there. Keys and callers are held as digests made with a
    random secret; the same caller has another digest for every key. Thread-safe.
    """

    def __init__(
        self,
        needed: int = 3,
        *,
        window: float = 3600,
        max_keys: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if needed < 2:
            raise ValueError("needed must be at least 2, or one caller alone could decide")
        if not window > 0 or max_keys < 1:
            raise ValueError("window must be above 0 and max_keys at least 1")
        self._needed = needed
        self._window = window
        self._max_keys = max_keys
        self._clock = clock
        self._secret = secrets.token_bytes(32)
        self._lock = threading.Lock()
        # Position n holds the keys with n + 1 callers: key digest -> caller digest -> last asked.
        self._groups: list[OrderedDict[bytes, dict[bytes, float]]] = [
            OrderedDict() for _ in range(needed)
        ]

    def admit(self, key: bytes | str, caller: bytes | str | None) -> bool:
        """Note that ``caller`` wants ``key``; returns whether its result may be shared now.

        Call it when a result was computed, and put the result into the shared cache if the answer
        is true. The same caller counts once, however often they ask. A caller who has not asked
        for ``window`` seconds does not count any more.
        """
        place = self._digest(b"key", key)
        who = None if caller is None else self._digest(b"caller", key, caller)
        now = self._clock()
        with self._lock:
            callers: dict[bytes, float] = {}
            for group in self._groups:
                if place in group:
                    callers = group.pop(place)
                    break
            callers = {one: last for one, last in callers.items() if now - last < self._window}
            if who is not None:
                callers.pop(who, None)
                if len(callers) == self._needed:  # enough are known: keep the latest ones
                    del callers[min(callers, key=callers.__getitem__)]
                callers[who] = now
            if callers:
                self._groups[len(callers) - 1][place] = callers
                if sum(map(len, self._groups)) > self._max_keys:
                    next(group for group in self._groups if group).popitem(last=False)
            return len(callers) >= self._needed

    def __len__(self) -> int:
        """Keys remembered now, including those whose callers are too long ago."""
        with self._lock:
            return sum(map(len, self._groups))

    def _digest(self, kind: bytes, *parts: bytes | str) -> bytes:
        digest = blake2b(key=self._secret, digest_size=_SIZE, person=kind)
        for part in parts:
            data = part.encode("utf-8", "surrogatepass") if isinstance(part, str) else part
            digest.update((b"s" if isinstance(part, str) else b"b") + len(data).to_bytes(8, "big"))
            digest.update(data)
        return digest.digest()
