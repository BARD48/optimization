"""The usual way: the run fails, and is started again from the beginning with a stronger option."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeVar

from velopt.concurrency.escalate_in_place.optimized import Escalation, StepReport

Option = TypeVar("Option")
S = TypeVar("S")


def restart_stronger(
    options: Sequence[Option],
    step: Callable[[Option, S], StepReport],
    new_state: Callable[[], S],
    *,
    after: int = 3,
    max_steps: int = 100,
) -> Escalation[Option, S]:
    """Each option starts with an empty state; after ``after`` failures in a row the next one."""
    used: list[Option] = []
    state = new_state()
    for option in options:
        state, stuck = new_state(), 0
        seen: set[object] = set()
        while len(used) < max_steps:
            used.append(option)
            report = step(option, state)
            if report.done:
                return Escalation(state, "done", tuple(used))
            repeat = report.mark is not None and report.mark in seen
            seen.add(report.mark)
            stuck = stuck + 1 if report.failed or repeat else 0
            if stuck == after:
                break
        else:
            return Escalation(state, "step limit", tuple(used))
    return Escalation(state, "nothing stronger", tuple(used))
