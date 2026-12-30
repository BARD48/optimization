"""The usual way: what was learned lives in memory and is gone after a restart."""

from __future__ import annotations

from collections.abc import Mapping


class MemoryLimits:
    def __init__(self, ceilings: Mapping[str, float]) -> None:
        self._ceilings = dict(ceilings)
        self._learned = dict(ceilings)

    def get(self, name: str) -> float:
        return self._learned[name]

    def learn(self, name: str, value: float) -> float:
        self._learned[name] = min(value, self._ceilings[name])
        return self._learned[name]
