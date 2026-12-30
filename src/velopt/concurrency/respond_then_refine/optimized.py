"""Answers after a short patience and offers one better version later.

An answer is complete without its extras: suggestions, a nicer order, a translated title. Waiting
for all of them makes the slowest one the speed of the answer. Here the answer holds the extras that
arrive within a short patience. The others go on beside it, and if they change the result, it is
offered once more.
"""

from __future__ import annotations

import asyncio
import itertools
import logging
import operator
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

T = TypeVar("T")

_requests = itertools.count(1)


@dataclass(frozen=True)
class Refined(Generic[T]):
    """One version of an answer.

    ``revision`` is ``(request, version)``. Of two results for the same place, the one with the
    higher revision is the one to show. ``final`` means that no other version of this request will
    come.
    """

    value: T
    revision: tuple[int, int]
    final: bool


class NewestShown(Generic[T]):
    """The place where results are shown. It never goes back to an older one."""

    def __init__(self) -> None:
        self.shown: Refined[T] | None = None

    def offer(self, result: Refined[T]) -> bool:
        """Take the result if it is newer than what is shown, and say whether it was taken."""
        if self.shown is not None and result.revision <= self.shown.revision:
            return False
        self.shown = result
        return True


def _log(name: str, error: Exception) -> None:
    logging.getLogger(__name__).warning("the answer goes without %s: %r", name, error)


async def refining(
    build: Callable[[Mapping[str, Any]], T],
    extras: Mapping[str, Callable[[], Awaitable[Any]]],
    *,
    patience: float,
    limit: float = 30.0,
    request: int | None = None,
    same: Callable[[T, T], object] = operator.eq,
    on_error: Callable[[str, Exception], object] = _log,
) -> AsyncGenerator[Refined[T], None]:
    """Yield an answer after at most ``patience`` seconds, and perhaps one better version of it.

    ``build(found)`` makes the answer from the extras that are there, by name; it is a quick, plain
    function and must work with none of them. All extras start at once. If some are missing when the
    patience is over, the answer is not ``final``; when they have ended, or after ``limit`` seconds,
    the answer is built again and offered if it is not the ``same``.

    An extra that fails or exceeds the limit is left out and reported to ``on_error(name, error)``;
    the consumer sees no error. An error of the first ``build`` is raised. One of the second is
    reported under the name ``"build"``, because the first answer is good.

    When the consumer closes the generator or is cancelled, the extras are cancelled and have ended
    before it returns. Use ``contextlib.aclosing`` to be sure of that. ``request`` is the first part
    of the revision; by default the calls of this process are numbered.
    """
    if not 0 <= patience <= limit:
        raise ValueError("0 <= patience <= limit must hold")
    number = next(_requests) if request is None else request
    found: dict[str, Any] = {}

    async def fetch(name: str, extra: Callable[[], Awaitable[Any]]) -> None:
        try:
            async with asyncio.timeout(limit):
                found[name] = await extra()
        except Exception as error:
            on_error(name, error)

    tasks = {asyncio.create_task(fetch(name, extra)) for name, extra in extras.items()}
    try:
        missing = tasks
        if tasks:
            _, missing = await asyncio.wait(tasks, timeout=patience)
        first = build(dict(found))
        yield Refined(first, (number, 0), final=not missing)
        if not missing:
            return
        await asyncio.wait(missing)
        try:
            second = build(dict(found))
            changed = not same(first, second)
        except Exception as error:
            on_error("build", error)
            return
        if changed:
            yield Refined(second, (number, 1), final=True)
    finally:
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks)
