"""The usual way: one budget for everything that is found."""

from __future__ import annotations

from velopt.concurrency.shape_quota.optimized import Verdict


class TotalBudget:
    """Admits the first ``total`` addresses, whatever they look like."""

    def __init__(self, total: int) -> None:
        if total < 1:
            raise ValueError("total must be at least 1")
        self._total = total
        self.admitted = 0

    def admit(self, address: str) -> Verdict:
        if self.admitted >= self._total:
            return Verdict(False, address, "budget")
        self.admitted += 1
        return Verdict(True, address)
