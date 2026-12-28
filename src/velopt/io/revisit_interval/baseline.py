"""The usual way: the same interval for every page, always."""

from __future__ import annotations

from dataclasses import dataclass, replace

from velopt.io.revisit_interval.optimized import Visit


@dataclass(frozen=True)
class FixedPlanner:
    interval: float

    def first(self, key: str, now: float, interval: float) -> Visit:
        return Visit(key, self.interval, now)

    def after(self, visit: Visit, now: float, changed: bool | None) -> Visit:
        return replace(visit, due=now + self.interval)
