"""Run steps that depend on each other, each as soon as its inputs are ready."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import Enum
from graphlib import CycleError, TopologicalSorter
from typing import Any, Final


class GraphError(ValueError):
    """The graph has a cycle or needs a step that does not exist. Nothing was started."""


class _Skipped(Enum):
    SKIPPED = "SKIPPED"

    def __repr__(self) -> str:
        return self.value


#: Return it from a step to leave out every step that needs it. It is also their output.
SKIPPED: Final = _Skipped.SKIPPED


@dataclass(frozen=True)
class Step:
    """``run`` is called with the outputs of the steps named in ``needs``, in that order."""

    run: Callable[..., Awaitable[Any]]
    needs: tuple[str, ...] = ()


async def _call(step: Step, inputs: Iterable[Any]) -> Any:
    return await step.run(*inputs)


async def _end(tasks: Iterable[asyncio.Task[Any]]) -> None:
    """Cancel each task once and wait for its cleanup; then a cancellation of our own continues."""
    tasks, held_back = list(tasks), None
    for task in tasks:
        task.cancel()
    while left := [task for task in tasks if not task.done()]:
        try:
            await asyncio.wait(left)
        except asyncio.CancelledError as error:
            held_back = error
    for task in tasks:
        if not task.cancelled():
            task.exception()  # looked at, so that the loop does not report it as unseen
    if held_back is not None:
        raise held_back


async def run_graph(steps: Mapping[str, Step], *, limit: int | None = None) -> dict[str, Any]:
    """Run all ``steps`` and return their outputs under their names, in the order of ``steps``.

    A step starts when everything it needs has ended, at most ``limit`` at a time. Steps that are
    ready together start in the order in which they became ready.

    A step that returns :data:`SKIPPED` leaves out every step that needs it, directly or through
    others. The first error cancels the running steps, waits for their cleanup and is raised;
    nothing else is started. A cancellation of the caller does the same.

    Raises :class:`GraphError` before anything runs if the graph is wrong.
    """
    if limit is not None and limit < 1:
        raise ValueError("limit must be at least 1")
    unknown = sorted({need for step in steps.values() for need in step.needs} - steps.keys())
    if unknown:
        raise GraphError(f"needed but not there: {', '.join(unknown)}")
    order = TopologicalSorter({name: step.needs for name, step in steps.items()})
    try:
        order.prepare()
    except CycleError as error:
        raise GraphError(f"steps need each other: {' -> '.join(error.args[1])}") from None

    outputs: dict[str, Any] = {}
    running: dict[asyncio.Task[Any], str] = {}
    ready: deque[str] = deque(order.get_ready())
    ended: asyncio.Queue[asyncio.Task[Any]] = asyncio.Queue()
    try:
        while ready or running:
            while ready and (limit is None or len(running) < limit):
                name = ready.popleft()
                inputs = [outputs[need] for need in steps[name].needs]
                if any(value is SKIPPED for value in inputs):
                    outputs[name] = SKIPPED
                    order.done(name)
                    ready.extend(order.get_ready())
                else:
                    task = asyncio.create_task(_call(steps[name], inputs), name=name)
                    task.add_done_callback(ended.put_nowait)
                    running[task] = name
            if running:
                task = await ended.get()
                outputs[running[task]] = task.result()
                order.done(running.pop(task))
                ready.extend(order.get_ready())
    finally:
        await _end(running)
    return {name: outputs[name] for name in steps}
