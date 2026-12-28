"""Two usual ways: an expiry time, or throwing everything away at any change."""

from __future__ import annotations

import time
from collections.abc import Callable, Hashable
from typing import Generic, TypeVar

V = TypeVar("V")


class ExpiringAnswers(Generic[V]):
    """An answer is served until its time is over, whatever has changed."""

    def __init__(self, ttl: float, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl = ttl
        self._clock = clock
        self._entries: dict[tuple[Hashable, Hashable], tuple[V, float]] = {}

    def get(self, scope: Hashable, key: Hashable, compute: Callable[[], V]) -> V:
        entry = self._entries.get((scope, key))
        if entry is None or self._clock() >= entry[1]:
            entry = (compute(), self._clock() + self._ttl)
            self._entries[scope, key] = entry
        return entry[0]


class ClearedAnswers(Generic[V]):
    """Any change in a scope ends all answers of that scope. Right, but wasteful."""

    def __init__(self) -> None:
        self._scopes: dict[Hashable, dict[Hashable, V]] = {}

    def changed(self, scope: Hashable) -> None:
        self._scopes.pop(scope, None)

    def get(self, scope: Hashable, key: Hashable, compute: Callable[[], V]) -> V:
        answers = self._scopes.setdefault(scope, {})
        if key not in answers:
            answers[key] = compute()
        return answers[key]
