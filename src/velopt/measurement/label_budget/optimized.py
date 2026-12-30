"""Put a limit on how many different values a metric label may take.

A metric keeps one series for every combination of label values, for as long as the process lives.
One label that carries a path, a user or an error text turns a metric into a leak, here and in the
system that collects it. A budget lets the first values through and calls every further one
"other", so sums stay right and only the detail of the surplus is lost.
"""

from __future__ import annotations

import threading


class LabelBudget:
    """At most ``limit`` different values of one label, plus ``other``. Safe for threads.

    Values are accepted in the order in which they come. Pass the ones that matter through
    :meth:`label` at start-up, and they have their place for sure.
    """

    def __init__(self, limit: int, *, other: str = "other") -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        self.limit, self.other = limit, other
        self._kept: set[str] = set()
        self._folded = 0
        self._lock = threading.Lock()

    def label(self, value: str) -> str:
        """``value`` if it has a place or gets one, else ``other``."""
        if value in self._kept:  # the usual case takes no lock: values are only ever added
            return value
        with self._lock:
            if value in self._kept:
                return value
            if len(self._kept) < self.limit and value != self.other:
                self._kept.add(value)
                return value
            self._folded += 1
            return self.other

    @property
    def folded(self) -> int:
        """How often ``other`` was the answer. If it grows fast, the label is badly chosen."""
        with self._lock:
            return self._folded

    def kept(self) -> list[str]:
        """The values that have a place, sorted."""
        with self._lock:
            return sorted(self._kept)
