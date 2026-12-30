"""The usual way: decisions belong to a hash of all rules, so any change ends them all."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Hashable, Iterable, Sequence
from typing import Any

from velopt.caching.selective_invalidation.optimized import Rule


class HashedRules:
    """The same decisions; ``replace`` forgets all of them if anything is different."""

    def __init__(
        self,
        rules: Iterable[Rule],
        matches: Callable[[Any, Any], bool],
        *,
        evaluate: Callable[[Sequence[Rule], Callable[[Any, Any], bool], Any], bool],
    ) -> None:
        self._rules = tuple(rules)
        self._matches = matches
        self._evaluate = evaluate
        self._hash = _hash(self._rules)
        self._decisions: dict[Hashable, bool] = {}

    def decide(self, request: Hashable) -> bool:
        if request not in self._decisions:
            self._decisions[request] = self._evaluate(self._rules, self._matches, request)
        return self._decisions[request]

    def replace(self, rules: Iterable[Rule]) -> int:
        self._rules = tuple(rules)
        present, forgotten = _hash(self._rules), 0
        if present != self._hash:
            self._hash, forgotten = present, len(self._decisions)
            self._decisions.clear()
        return forgotten


def _hash(rules: Sequence[Rule]) -> str:
    return hashlib.sha256(repr(rules).encode()).hexdigest()
