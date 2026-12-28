"""The usual way: one round trip for the step, and one more for each check."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from functools import partial
from typing import Any, TypeVar

from velopt.concurrency.bundled_followup.optimized import Check, Checked

R = TypeVar("R")
T = TypeVar("T")

#: One trip to where the work runs: it awaits what it is given there and brings the answer back.
Send = Callable[[Callable[[], Awaitable[Any]]], Awaitable[Any]]


async def step_then_checks(
    send: Send,
    step: Callable[[], Awaitable[R]],
    checks: Mapping[str, Check[T]],
    *,
    changed: Callable[[R], Sequence[T]],
) -> Checked[R]:
    """The caller asks for the step, reads the answer, and then asks for each check."""
    result = await send(step)
    items = list(changed(result))
    findings = {}
    for name, check in checks.items():
        findings[name] = list(await send(partial(check, items))) if items else ()
    return Checked(result, findings)
