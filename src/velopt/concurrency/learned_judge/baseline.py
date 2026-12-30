"""The usual way: the expensive judge decides every case, and its verdicts are only logged."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from velopt.concurrency.learned_judge.optimized import Case, Judgement, LearnedCounts


class AlwaysExpensive:
    """The same method and the same counts, without a classifier."""

    def __init__(self, expensive: Callable[[Case], Awaitable[bool]], *, version: str) -> None:
        self._expensive, self.version = expensive, version
        self.counts = LearnedCounts()

    async def judge(self, case: Case) -> Judgement:
        yes = bool(await self._expensive(case))
        self.counts.expensive += 1
        return Judgement(yes, "expensive", self.version)
