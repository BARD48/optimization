"""When steps keep failing, hand the run over to a stronger option instead of starting again.

A run uses the cheapest option first. After several failed or repeated steps in a row it goes on
with the next one, on a checked copy of the state gathered so far. Progress resets the count. The
way is one way only, and when nothing stronger is left the run ends and says so.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

Option = TypeVar("Option")
S = TypeVar("S")


@dataclass(frozen=True)
class StepReport:
    """What one step did. ``done`` ends the run. A ``mark`` names what the step did or found:
    seeing a mark again is a repeat, and a repeat is not progress."""

    done: bool = False
    failed: bool = False
    mark: Hashable = None


@dataclass(frozen=True)
class Escalation(Generic[Option, S]):
    """``reason`` is ``done``, ``nothing stronger``, ``state rejected`` or ``step limit``.

    ``used`` holds the option of every step, in order.
    """

    state: S
    reason: str
    used: tuple[Option, ...]

    @property
    def done(self) -> bool:
        return self.reason == "done"


class Escalator(Generic[Option, S]):
    """``options`` from the weakest to the strongest; ``after`` steps without progress switch.

    ``step(option, state)`` does one step, may change ``state`` in place and reports on it. At a
    switch the stronger option gets ``copy(state)``, so that it shares no object with the weaker
    one, and ``check`` must accept that copy. The count of steps without progress starts anew after
    a switch; marks seen stay seen. What ``step``, ``copy`` or ``check`` raise is raised.
    An instance holds no run state and may be shared.
    """

    def __init__(
        self,
        options: Sequence[Option],
        *,
        after: int = 3,
        check: Callable[[S], bool] | None = None,
        copy: Callable[[S], S] = copy.deepcopy,
    ) -> None:
        if not options:
            raise ValueError("at least one option")
        if after < 1:
            raise ValueError("after must be at least 1")
        self._options = tuple(options)
        self._after = after
        self._check = check
        self._copy = copy

    def run(
        self, step: Callable[[Option, S], StepReport], state: S, *, max_steps: int = 100
    ) -> Escalation[Option, S]:
        if max_steps < 0:
            raise ValueError("max_steps must not be negative")
        level, stuck = 0, 0
        seen: set[Hashable] = set()
        used: list[Option] = []
        while len(used) < max_steps:
            option = self._options[level]
            used.append(option)
            report = step(option, state)
            if report.done:
                return Escalation(state, "done", tuple(used))
            repeat = report.mark is not None and report.mark in seen
            if report.mark is not None:
                seen.add(report.mark)
            stuck = stuck + 1 if report.failed or repeat else 0
            if stuck < self._after:
                continue
            if level + 1 == len(self._options):
                return Escalation(state, "nothing stronger", tuple(used))
            handed = self._copy(state)
            if self._check is not None and not self._check(handed):
                return Escalation(state, "state rejected", tuple(used))
            state, level, stuck = handed, level + 1, 0
        return Escalation(state, "step limit", tuple(used))
