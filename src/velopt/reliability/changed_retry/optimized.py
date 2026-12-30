"""Tries a deterministic failure once more with one setting changed, and keeps the better result.

The same input with the same settings fails in the same way, however often it is tried. Something
has to change, and it should be one thing, so that everybody can see what helped. The second result
is not better because it is newer: whichever shows fewer signs of failure is kept.
"""

from __future__ import annotations

import math
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

R = TypeVar("R")


@dataclass(frozen=True)
class KeptResult(Generic[R]):
    """``value`` and its ``signals`` of failure.

    ``changed`` says that it comes from the second run. ``other_signals`` are those of the result
    that was not kept: infinite if that run raised an exception, ``None`` if there was one run.
    """

    value: R
    signals: float
    changed: bool = False
    other_signals: float | None = None

    @property
    def runs(self) -> int:
        return 1 if self.other_signals is None else 2


@dataclass(frozen=True)
class _Run(Generic[R]):
    value: Any
    signals: float
    error: Exception | None = None


def _changed(settings: Mapping[str, Any], change: Mapping[str, Any]) -> dict[str, Any]:
    if len(change) != 1:
        raise ValueError("change must name exactly one setting")
    ((name, value),) = change.items()
    if name not in settings:
        raise ValueError(f"{name!r} is not one of the settings")
    if settings[name] is value or settings[name] == value:
        raise ValueError(f"{name!r} is {value!r} already; the same run would fail again")
    return {**settings, name: value}


def _judged(value: R, signals: Callable[[R], float]) -> _Run[R]:
    count = signals(value)
    if not count >= 0:
        raise ValueError(f"signals must be a number from 0 up, not {count!r}")
    return _Run(value, count)


def _better(first: _Run[R], second: _Run[R], change: Mapping[str, Any]) -> KeptResult[R]:
    if second.signals < first.signals:
        return KeptResult(second.value, second.signals, True, first.signals)
    if first.error is not None:
        first.error.add_note(f"a second run with {dict(change)} failed too: {second.error!r}")
        raise first.error
    return KeptResult(first.value, first.signals, False, second.signals)


def retry_with_change(
    run: Callable[..., R],
    settings: Mapping[str, Any],
    *,
    change: Mapping[str, Any],
    signals: Callable[[R], float],
    acceptable: float = 0,
) -> KeptResult[R]:
    """Call ``run(**settings)`` and, if the result looks bad, once more with ``change`` applied.

    ``signals(result)`` counts the signs of failure: broken lines, repetitions, missing fields. Up
    to ``acceptable`` of them the first result is returned. Otherwise the second run decides, and
    the result with fewer signals is kept; on a tie the first one. ``change`` replaces the value of
    exactly one setting and must differ from the present one.

    An exception counts as worse than any result. If both runs raise, the first exception is raised,
    with a note about the second. An error of ``signals`` is raised, for it says nothing about the
    result. Without state; as thread-safe as ``run`` is.
    """
    second_settings = _changed(settings, change)

    def attempt(chosen: Mapping[str, Any]) -> _Run[R]:
        try:
            value = run(**chosen)
        except Exception as error:
            return _Run(None, math.inf, error)
        return _judged(value, signals)

    first = attempt(settings)
    if first.error is None and first.signals <= acceptable:
        return KeptResult(first.value, first.signals)
    return _better(first, attempt(second_settings), change)


async def retry_with_change_async(
    run: Callable[..., Awaitable[R]],
    settings: Mapping[str, Any],
    *,
    change: Mapping[str, Any],
    signals: Callable[[R], float],
    acceptable: float = 0,
) -> KeptResult[R]:
    """The same for a coroutine function. A cancellation passes at once and is no failure."""
    second_settings = _changed(settings, change)

    async def attempt(chosen: Mapping[str, Any]) -> _Run[R]:
        try:
            value = await run(**chosen)
        except Exception as error:
            return _Run(None, math.inf, error)
        return _judged(value, signals)

    first = await attempt(settings)
    if first.error is None and first.signals <= acceptable:
        return KeptResult(first.value, first.signals)
    return _better(first, await attempt(second_settings), change)
