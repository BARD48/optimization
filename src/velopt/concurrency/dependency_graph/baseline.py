"""The usual way: sort the steps and run them one after another."""

from __future__ import annotations

from collections.abc import Mapping
from graphlib import CycleError, TopologicalSorter
from typing import Any

from velopt.concurrency.dependency_graph.optimized import SKIPPED, GraphError, Step


async def run_graph(steps: Mapping[str, Step], *, limit: int | None = None) -> dict[str, Any]:
    """The same outputs, in series. ``limit`` changes nothing here."""
    try:
        order = list(TopologicalSorter({n: step.needs for n, step in steps.items()}).static_order())
    except CycleError as error:
        raise GraphError(f"steps need each other: {' -> '.join(error.args[1])}") from None
    if unknown := sorted(set(order) - steps.keys()):
        raise GraphError(f"needed but not there: {', '.join(unknown)}")
    outputs: dict[str, Any] = {}
    for name in order:
        inputs = [outputs[need] for need in steps[name].needs]
        skip = any(value is SKIPPED for value in inputs)
        outputs[name] = SKIPPED if skip else await steps[name].run(*inputs)
    return {name: outputs[name] for name in steps}
