"""The usual way: after a refusal throw away the older half and hope."""

from __future__ import annotations

from collections.abc import Iterable

from velopt.reliability.degrade_in_order.optimized import NothingLeft, RequestPart


class CutOnAGuess:
    """Used like a descent. Whatever is cut is gone without a trace."""

    def __init__(self, parts: Iterable[RequestPart]) -> None:
        self.parts = tuple(parts)
        self.applied: tuple[str, ...] = ()

    def refused(self, *, units: float | None = None, capacity: float | None = None) -> None:
        cuttable = [part for part in self.parts if not part.essential]
        if not cuttable:
            raise NothingLeft(self.applied, sum(len(part.text) for part in self.parts))
        gone = {id(part) for part in cuttable[: (len(cuttable) + 1) // 2]}
        self.parts = tuple(part for part in self.parts if id(part) not in gone)
        self.applied = (*self.applied, "cut the older half")
