"""The usual way: run the whole pipeline after each change."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from velopt.caching.changed_step_replay.optimized import Step, StepRun


class RunAll:
    """The interface of ``StepRunner``. The steps must be given in an order that works."""

    def run(self, steps: Iterable[Step], inputs: Mapping[str, Any]) -> StepRun:
        values, executed = dict(inputs), []
        for step in steps:
            values[step.name] = step.run(*(values[name] for name in step.needs))
            executed.append(step.name)
        return StepRun({name: values[name] for name in executed}, tuple(executed))
