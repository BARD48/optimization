"""A limit given in a unit that is costly to count, enforced mostly by counting bytes.

Counting tokens (or glyphs, or pages of a layout) for every item only to see that it is far below
the limit wastes most of the counting. Here the worst observed number of units per byte is kept
for each kind of input. An item that is within the limit even at that ratio is accepted without
counting; one that is beyond it even at the best ratio is refused; only the rest is counted.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class BoundVerdict:
    """``counted`` is the exact count, or ``None`` when the bytes settled the question."""

    fits: bool
    size: int
    counted: int | None = None


class CheapBound:
    """Is ``count(text) <= limit``, asked cheaply.

    ``margin`` is the safety added to the worst ratio (0.1: inputs may be 10 % denser than any
    seen). ``overhead`` is what the counter adds to every item whatever its size. A kind that was
    never calibrated is counted exactly. The acceptance rests on measurements and not on proof:
    calibrate on inputs like the real ones and :meth:`audit` some of them. Thread-safe.
    """

    def __init__(
        self,
        limit: int,
        count: Callable[[str], int],
        *,
        margin: float = 0.1,
        overhead: int = 0,
    ) -> None:
        if limit < 0 or overhead < 0 or not margin >= 0:
            raise ValueError("limit, overhead and margin must not be negative")
        self.limit, self.margin, self.overhead = limit, margin, overhead
        self._count = count
        self._lock = threading.Lock()
        self._ratios: dict[str, tuple[float, float]] = {}  # kind -> (best, worst) units per byte

    def calibrate(self, kind: str, samples: Iterable[str]) -> None:
        """Learn the ratios of a kind from samples. Adds to what is known."""
        seen = 0
        for text in samples:
            seen += self._learn(kind, _size(text), self._count(text))
        if not seen:
            raise ValueError("calibration needs at least one sample that is not empty")

    @property
    def ratios(self) -> Mapping[str, tuple[float, float]]:
        """Kind to (best, worst) units per byte."""
        with self._lock:
            return dict(self._ratios)

    def byte_limit(self, kind: str) -> int | None:
        """Bytes up to which an item of this kind is accepted uncounted; ``None``: unknown kind."""
        known = self._ratios.get(kind)
        if known is None:
            return None
        room = self.limit - self.overhead
        return max(0, int(room / (known[1] * (1 + self.margin)))) if known[1] else None

    def check(self, text: str, kind: str) -> BoundVerdict:
        size = _size(text)
        known = self._ratios.get(kind)
        if known is not None:
            best, worst = known
            if self.overhead + size * worst * (1 + self.margin) <= self.limit:
                return BoundVerdict(True, size)
            if self.overhead + size * best / (1 + self.margin) > self.limit:
                return BoundVerdict(False, size)
        counted = self._count(text)
        if known is not None:
            self._learn(kind, size, counted)
        return BoundVerdict(counted <= self.limit, size, counted)

    def audit(self, text: str, kind: str) -> bool:
        """Count one item of a calibrated kind exactly. ``True``: its ratio was outside what was
        known, and the bound has been adjusted."""
        if kind not in self._ratios:
            raise KeyError(kind)
        before = self._ratios[kind]
        self._learn(kind, _size(text), self._count(text))
        return self._ratios[kind] != before

    def _learn(self, kind: str, size: int, counted: int) -> bool:
        if not size:
            return False
        ratio = max(0, counted - self.overhead) / size
        with self._lock:
            best, worst = self._ratios.get(kind, (ratio, ratio))
            self._ratios[kind] = (min(best, ratio), max(worst, ratio))
        return True


def _size(text: str) -> int:
    """Bytes in UTF-8, without encoding the common all-ASCII case."""
    return len(text) if text.isascii() else len(text.encode("utf-8", "surrogatepass"))
