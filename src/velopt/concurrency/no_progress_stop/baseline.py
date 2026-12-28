"""The usual way: a fixed number of rounds, whatever they bring."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from velopt.concurrency.no_progress_stop.optimized import NextStep, RoundReport


class FixedRounds:
    """Asks for the next round until the number is reached. It does not look at the results."""

    def __init__(self, rounds: int) -> None:
        self._most, self.rounds = rounds, 0

    def round(self, results: Iterable[Any]) -> RoundReport:
        self.rounds += 1
        done = self.rounds >= self._most
        step = NextStep.STOP if done else NextStep.GO_ON
        return RoundReport(step, f"round {self.rounds} of {self._most}", 0, 0)
