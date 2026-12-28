"""Redo stored decisions under new rules a budget at a time.

New rules make every stored decision stale at once. Deciding all of them again at once overloads
whatever decides; dropping them leaves nothing to answer with. Here each decision keeps the version
of the rules it was made under and stays in force, marked, until it is redone: first those that are
asked for, then those that must not outlive their rules, then the oldest. A decision of that strict
kind is not served once its rules are old.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from threading import Lock
from typing import Any, Generic, TypeVar

K = TypeVar("K", bound=Hashable)
D = TypeVar("D")


@dataclass(frozen=True)
class Answer(Generic[D]):
    """``current`` is ``False`` for a decision of older rules, which is still in force.

    ``withheld`` means there is one, but it must not be used and the budget is spent.
    """

    value: D | None
    version: int
    current: bool
    withheld: bool = False


@dataclass
class _Stored:
    value: Any
    version: int
    strict: bool


class RuleRefresh(Generic[K, D]):
    """``decide(key, version)`` decides under the rules of that version.

    At most ``budget`` decisions are redone in each period of ``period`` seconds. A decision that
    was never made is always made at once: that is not a redo. ``strict(value)`` says that a
    decision must not be served under newer rules. :meth:`export` and ``stored`` keep the decisions
    and their versions, so a restart goes on where it was. Thread-safe.
    """

    def __init__(
        self,
        decide: Callable[[K, int], D],
        *,
        budget: int,
        period: float,
        strict: Callable[[D], bool] = lambda value: False,
        version: int = 1,
        stored: Iterable[tuple[K, D, int]] = (),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if budget < 1 or not 0 < period < math.inf:
            raise ValueError("budget must be at least 1 and period a positive number")
        self._decide = decide
        self._budget = budget
        self._period = period
        self._strict = strict
        self._version = version
        self._clock = clock
        self._lock = Lock()
        self._start = clock()
        self._window = 0
        self._spent = 0
        self._store: dict[K, _Stored] = {
            key: _Stored(value, made, strict(value)) for key, value, made in stored
        }
        #: stale keys that were asked for, in the order of the first request
        self._asked: dict[K, None] = {}

    @property
    def version(self) -> int:
        return self._version

    def set_version(self, version: int) -> None:
        """Put newer rules in force. Decisions under way are stored with the version they used."""
        with self._lock:
            if version <= self._version:
                raise ValueError(f"the version must grow: {self._version} -> {version}")
            self._version = version

    def counts(self) -> tuple[int, int]:
        """How many stored decisions are current, and how many are of older rules."""
        with self._lock:
            current = sum(s.version == self._version for s in self._store.values())
            return current, len(self._store) - current

    def export(self) -> list[tuple[K, D, int]]:
        with self._lock:
            return [(key, s.value, s.version) for key, s in self._store.items()]

    def get(self, key: K) -> Answer[D]:
        """The decision in force for ``key``. A stale one is noted to be redone first.

        What ``decide`` raises for a decision made here is raised.
        """
        with self._lock:
            held = self._store.get(key)
            version = self._version
            if held is not None:
                if held.version == version:
                    return Answer(held.value, version, True)
                self._asked[key] = None
                if not held.strict:
                    return Answer(held.value, held.version, False)
                if not self._pay():
                    return Answer(None, held.version, False, withheld=True)
        value = self._make(key, version)
        return Answer(value, version, version == self._version)

    def redo(self) -> int:
        """Redo stale decisions while this period's budget lasts. Returns how many were redone.

        A decision that fails stays stale and goes to the end of the line; its error is not raised.
        """
        with self._lock:
            version = self._version
            order = self._queue()
        done = 0
        for key in order:
            with self._lock:
                held = self._store.get(key)
                if held is None or held.version >= version:
                    continue
                if not self._pay():
                    break
            try:
                self._make(key, version)
            except Exception:
                with self._lock:
                    self._asked.pop(key, None)
                    self._store[key] = self._store.pop(key)
            else:
                done += 1
        return done

    def _queue(self) -> list[K]:
        stale = [k for k, s in self._store.items() if s.version < self._version]
        asked = [k for k in self._asked if k in self._store]
        rest = [k for k in stale if k not in self._asked]
        rest.sort(key=lambda k: (not self._store[k].strict, self._store[k].version))
        return asked + rest

    def _pay(self) -> bool:
        window = int((self._clock() - self._start) // self._period)
        if window != self._window:
            self._window, self._spent = window, 0
        if self._spent >= self._budget:
            return False
        self._spent += 1
        return True

    def _make(self, key: K, version: int) -> D:
        value = self._decide(key, version)
        with self._lock:
            held = self._store.get(key)
            if held is None or held.version <= version:
                self._store[key] = _Stored(value, version, self._strict(value))
                if version == self._version:
                    self._asked.pop(key, None)
        return value
