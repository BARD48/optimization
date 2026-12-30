"""Three outcomes of reading an answer, where a list knows only two.

An empty list that stands for "no results" and also for "the answer could not be parsed" makes a
broken partner look like a quiet one. Here the outcome is a value of its own: ``Ok`` with items,
``Empty``, or ``Unusable`` with a reason. Whoever wants the items has to say what happens in the
other two cases.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Generic, TypeVar, assert_never

T = TypeVar("T")
R = TypeVar("R")


class UnusableAnswer(ValueError):
    """Raise this in a parser. ``reason`` gets into logs: a short code, no part of the answer."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# ``str`` and ``repr`` of an outcome never show what was in the answer, so all three can be logged.


@dataclass(frozen=True, slots=True)
class Ok(Generic[T]):
    items: tuple[T, ...] = field(repr=False)
    repairs: int = 0  #: how many repairs it took

    def __str__(self) -> str:
        return f"ok, {len(self.items)} items, {self.repairs} repairs"


@dataclass(frozen=True, slots=True)
class Empty:
    """The answer was understood, and there is nothing in it."""

    repairs: int = 0

    def __str__(self) -> str:
        return f"empty, {self.repairs} repairs"


@dataclass(frozen=True, slots=True)
class Unusable:
    """Nobody knows what the answer meant to say."""

    reason: str
    repairs: int = 0

    def __str__(self) -> str:
        return f"unusable ({self.reason}), {self.repairs} repairs"


Outcome = Ok[T] | Empty | Unusable


def interpret(
    raw: str,
    parse: Callable[[str], Sequence[T]],
    *,
    repair: Callable[[str, str], str] | None = None,
    max_repairs: int = 1,
) -> Outcome[T]:
    """Parse an answer and say which of the three cases it is.

    ``parse`` returns the items, or raises: :class:`UnusableAnswer` with a reason, or whatever a
    parser runs into with malformed input (``ValueError``, ``LookupError``, ``TypeError``,
    ``AttributeError``, ``RecursionError``), of which only the type's name is kept. Returning
    ``None`` or a text instead of a list of items is unusable too.

    ``repair(raw, reason)`` may return a better text, for instance by asking the partner again. It
    is called at most ``max_repairs`` times. An ``Exception`` it raises ends the attempts. Other
    errors, among them ``MemoryError`` and cancellation, go to the caller.
    """
    if max_repairs < 0:
        raise ValueError("max_repairs cannot be negative")
    repairs = 0
    while True:
        try:
            items = parse(raw)
            if items is None or isinstance(items, str | bytes):
                raise UnusableAnswer(f"parser returned {type(items).__name__}")
            found = tuple(items)
        except UnusableAnswer as error:
            reason = error.reason
        except (ValueError, LookupError, TypeError, AttributeError, RecursionError) as error:
            reason = type(error).__name__
        else:
            return Ok(found, repairs) if found else Empty(repairs)
        if repair is None or repairs == max_repairs:
            return Unusable(reason, repairs)
        repairs += 1
        try:
            raw = repair(raw, reason)
        except MemoryError:
            raise
        except Exception as error:
            return Unusable(f"{reason}; repair failed with {type(error).__name__}", repairs)


def resolve(
    outcome: Outcome[T],
    *,
    ok: Callable[[tuple[T, ...]], R],
    empty: Callable[[], R],
    unusable: Callable[[str], R],
) -> R:
    """Handle all three cases. Leaving one out is an error at the call, not a surprise later."""
    match outcome:
        case Ok():
            return ok(outcome.items)
        case Empty():
            return empty()
        case Unusable():
            return unusable(outcome.reason)
        case _:
            assert_never(outcome)
