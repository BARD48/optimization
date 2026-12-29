"""The usual way: whatever is detected goes to the judge."""

from __future__ import annotations

from collections.abc import Callable
from typing import Generic, TypeVar

E = TypeVar("E")


class AlwaysJudge(Generic[E]):
    """``wanted(evidence)`` asks ``judge``, every time, and counts the calls."""

    def __init__(self, judge: Callable[[E], bool]) -> None:
        self._judge = judge
        self.calls = 0

    def wanted(self, evidence: E) -> bool:
        self.calls += 1
        return self._judge(evidence)
