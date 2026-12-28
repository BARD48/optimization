"""Stop sending an option to a target that has refused it, and only to that one.

Servers of one kind differ in what they support. Code that tries the better way first and falls
back pays for a refused call each time. Remembering the refusal is easy; remembering it for the
right reason is not, because a refused call can have many causes. The proof used here: the same
call without the option succeeded.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import TypeVar

T = TypeVar("T")


class CapabilityMemory:
    """For ``ttl`` seconds, which target does not support which option.

    ``refused(error)`` says whether an exception **may** mean "unsupported option", such as the
    status 400 of an HTTP server. A timeout or a wrong password does not. At most ``max_entries``
    pairs of target and option are kept, the oldest one goes first. After ``ttl`` the option is
    tried again, because servers are updated. Thread-safe.
    """

    def __init__(
        self,
        refused: Callable[[Exception], bool],
        *,
        ttl: float = 3600,
        max_entries: int = 1000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not ttl > 0:
            raise ValueError("ttl must be above 0")
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._refused = refused
        self._ttl = ttl
        self._max_entries = max_entries
        self._clock = clock
        self._lock = threading.Lock()
        self._unsupported: OrderedDict[tuple[Hashable, Hashable], float] = OrderedDict()

    def may_support(self, target: Hashable, option: Hashable) -> bool:
        """``False`` if ``target`` is known not to support ``option``."""
        with self._lock:
            until = self._unsupported.get((target, option))
            if until is not None and self._clock() >= until:
                del self._unsupported[target, option]
                until = None
            return until is None

    def learn_unsupported(self, target: Hashable, option: Hashable) -> None:
        """Remember it. Call this only after the same call without the option has succeeded."""
        with self._lock:
            self._unsupported[target, option] = self._clock() + self._ttl
            self._unsupported.move_to_end((target, option))
            if len(self._unsupported) > self._max_entries:
                self._unsupported.popitem(last=False)

    def call(
        self,
        target: Hashable,
        option: Hashable,
        with_option: Callable[[], T],
        without: Callable[[], T],
    ) -> T:
        """``with_option()`` where that may work, otherwise ``without()``.

        If ``with_option`` raises an error that ``refused`` accepts, ``without`` is called. If that
        succeeds, the option is remembered as unsupported by ``target``. If it fails as well, the
        option was not the reason: its error reaches the caller and nothing is learned. An error
        that ``refused`` does not accept reaches the caller at once.
        """
        if not self.may_support(target, option):
            return without()
        try:
            return with_option()
        except Exception as error:
            if not self._refused(error):
                raise
        result = without()
        self.learn_unsupported(target, option)
        return result

    def __len__(self) -> int:
        """Number of pairs that are remembered, including expired ones nobody has asked for."""
        return len(self._unsupported)
