"""The usual way: reuse whenever the check passes, however long ago the source was read."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from velopt.caching.reuse_streak_cap.optimized import Reused


class AlwaysReuse:
    def __init__(
        self, full: Callable[[Any], Any], derive: Callable[[Any, Any], Any | None]
    ) -> None:
        self._full, self._derive = full, derive
        self._chains: dict[Hashable, tuple[Any, int]] = {}

    def get(self, key: Hashable, source: Any) -> Reused[Any]:
        if key in self._chains:
            previous, reuses = self._chains[key]
            value = self._derive(previous, source)
            if value is not None:
                self._chains[key] = (value, reuses + 1)
                return Reused(value, "reused", reuses + 1)
            reason = "check failed"
        else:
            reason = "first"
        value = self._full(source)
        self._chains[key] = (value, 0)
        return Reused(value, reason, 0)
