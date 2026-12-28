"""Force a full recomputation after several reuses in a row.

A result made from the previous result is cheap, and a check says that it is close enough. The
check sees one step only: if each step loses a little, many steps lose a lot while every check
passes. Here the steps since the last full run are counted, and after ``max_reuses`` of them, or
when that run is older than ``max_age``, the result is computed from the source again.
"""

from __future__ import annotations

import math
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from dataclasses import dataclass, field
from threading import Lock
from typing import Any, Generic, TypeVar

S = TypeVar("S")
R = TypeVar("R")


@dataclass(frozen=True)
class Reused(Generic[R]):
    """``reason`` is ``reused``, or why the source was used: ``first``, ``check failed``,
    ``streak`` or ``age``. ``reuses`` counts the steps since the last full run."""

    value: R
    reason: str
    reuses: int

    @property
    def full_run(self) -> bool:
        return self.reason != "reused"


@dataclass
class _Chain:
    lock: Lock = field(default_factory=Lock)
    made: bool = False
    value: Any = None
    reuses: int = 0
    full_at: float = 0.0


class ReuseChain(Generic[S, R]):
    """One chain of results for each key.

    ``full(source)`` computes from the source. ``derive(previous, source)`` computes from the
    previous result, and returns ``None`` when it cannot or when its result fails the check.
    At most ``max_chains`` are kept, the least recently used is forgotten and starts with a full
    run. Calls for one chain run one after another; thread-safe.
    """

    def __init__(
        self,
        full: Callable[[S], R],
        derive: Callable[[R, S], R | None],
        *,
        max_reuses: int = 5,
        max_age: float = math.inf,
        max_chains: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_reuses < 0:
            raise ValueError("max_reuses must not be negative")
        if not max_age > 0:
            raise ValueError("max_age must be positive")
        if max_chains < 1:
            raise ValueError("max_chains must be at least 1")
        self._full = full
        self._derive = derive
        self._max_reuses = max_reuses
        self._max_age = max_age
        self._max_chains = max_chains
        self._clock = clock
        self._lock = Lock()
        self._chains: OrderedDict[Hashable, _Chain] = OrderedDict()

    def get(self, key: Hashable, source: S) -> Reused[R]:
        """The result for ``source``, which follows the last one of this chain.

        An error of ``full`` or ``derive`` is raised and leaves the chain as it was.
        """
        chain = self._chain(key)
        with chain.lock:
            reason = self._why_full(chain)
            if reason is None:
                value = self._derive(chain.value, source)
                if value is not None:
                    chain.value, chain.reuses = value, chain.reuses + 1
                    return Reused(value, "reused", chain.reuses)
                reason = "check failed"
            started = self._clock()
            value = self._full(source)
            chain.made, chain.value, chain.reuses, chain.full_at = True, value, 0, started
            return Reused(value, reason, 0)

    def forget(self, key: Hashable) -> None:
        with self._lock:
            self._chains.pop(key, None)

    def _why_full(self, chain: _Chain) -> str | None:
        if not chain.made:
            return "first"
        if chain.reuses >= self._max_reuses:
            return "streak"
        if self._clock() - chain.full_at >= self._max_age:
            return "age"
        return None

    def _chain(self, key: Hashable) -> _Chain:
        with self._lock:
            chain = self._chains.get(key)
            if chain is None:
                chain = self._chains[key] = _Chain()
                if len(self._chains) > self._max_chains:
                    self._chains.popitem(last=False)
            else:
                self._chains.move_to_end(key)
            return chain
