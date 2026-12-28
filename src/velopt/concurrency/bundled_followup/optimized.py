"""Do a step and, on what it changed, the checks that the caller would ask for next.

A caller that works in small steps often asks for the same cheap check after each one, in a round
trip of its own. Running the check where the step runs, on the changed outputs only, saves the
trip. The step's result is the main thing: a check that fails or takes too long is reported as
not done, never as a failure of the step.

Checks must only read. They must not ignore cancellation, or the time limit cannot end them.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Generic, TypeVar

R = TypeVar("R")
T = TypeVar("T")

Check = Callable[[Sequence[T]], Awaitable[Sequence[str]]]


@dataclass(frozen=True)
class Checked(Generic[R]):
    """``findings`` holds the answer of each check that ran; ``unchecked`` why one did not."""

    result: R
    findings: Mapping[str, Sequence[str]] = field(default_factory=dict)
    unchecked: Mapping[str, str] = field(default_factory=dict)


async def with_checks(
    step: Callable[[], Awaitable[R]],
    checks: Mapping[str, Check[T]],
    *,
    changed: Callable[[R], Sequence[T]],
    timeout: float | None = 5.0,
) -> Checked[R]:
    """Await ``step``, then every check at once on ``changed(result)``.

    If nothing changed, no check runs. What the step raises is raised and nothing is checked. An
    exception of a check or of ``changed`` lands in ``unchecked``, and so does a check that has not
    answered within ``timeout`` seconds (one limit for all of them together). Cancelling this call
    cancels the checks and waits for them.
    """
    if timeout is not None and not timeout > 0:
        raise ValueError("timeout must be positive, or None for no limit")
    result = await step()
    try:
        items = list(changed(result))
    except Exception as error:
        return Checked(result, unchecked={name: _why(error) for name in checks})
    if not items or not checks:
        return Checked(result, dict.fromkeys(checks, ()))

    async def one(check: Check[T]) -> list[str]:
        return list(await check(items))

    tasks = {name: asyncio.ensure_future(one(check)) for name, check in checks.items()}
    try:
        await asyncio.wait(tasks.values(), timeout=timeout)
    finally:
        for task in tasks.values():
            task.cancel()  # does nothing to a finished one
        await asyncio.wait(tasks.values())
    findings: dict[str, Sequence[str]] = {}
    unchecked: dict[str, str] = {}
    for name, task in tasks.items():
        if task.cancelled():
            unchecked[name] = "no answer in time"
        elif (failure := task.exception()) is not None:
            unchecked[name] = _why(failure)
        else:
            findings[name] = task.result()
    return Checked(result, findings, unchecked)


def _why(error: BaseException) -> str:
    return f"{type(error).__name__}: {error}"
