"""Find an input for which a new function does not behave like the old one, and make it small.

A few examples show that the usual cases work. Bugs of fast code live elsewhere: at block borders,
with duplicates, in empty input, in which error is raised. The old function knows the right answer
for every input, so inputs can be made up by the hundred. When one shows a difference, it is cut
down as long as the difference stays: a list of two numbers explains more than one of ninety.
"""

from __future__ import annotations

import copy
import math
import operator
import random
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Outcome:
    """What a call did: it returned ``value``, or raised an exception of the type ``error``."""

    value: Any = None
    error: type[Exception] | None = None

    def __str__(self) -> str:
        return f"raises {self.error.__name__}" if self.error else f"returns {self.value!r}"


@dataclass(frozen=True)
class Difference:
    """The smallest arguments found for which the two functions differ, and what each did."""

    arguments: tuple[Any, ...]
    expected: Outcome
    actual: Outcome
    first_found: tuple[Any, ...]
    inputs_tried: int
    shrinks_tried: int

    def __str__(self) -> str:
        shown = ", ".join(map(repr, self.arguments))
        return f"for ({shown}) the reference {self.expected}, the candidate {self.actual}"


def _outcome(function: Callable[..., Any], arguments: tuple[Any, ...]) -> Outcome:
    # Each call gets its own copy: a function that changes its input must not change the next call.
    own = copy.deepcopy(arguments)
    try:
        return Outcome(value=function(*own))
    except Exception as error:
        return Outcome(error=type(error))


def _smaller(value: Any) -> Iterator[Any]:
    """Simpler values of the same type, the boldest first. Nothing for types it does not know."""
    if isinstance(value, bool):
        if value:
            yield False
    elif isinstance(value, int):
        if value:
            size = abs(value)
            less = (0, size // 2, size - 1) if value > 0 else (0, size, -(size // 2), 1 - size)
            yield from dict.fromkeys(less)
    elif isinstance(value, float):
        if value and math.isfinite(value):
            yield 0.0
            yield from (float(n) for n in (int(value), int(value / 2)) if 0 != n != value)
    elif isinstance(value, str | bytes | list):
        step = len(value)
        while step:  # leave out everything, then each half, each quarter, ..., each item
            for start in range(0, len(value), step):
                yield value[:start] + value[start + step :]  # type: ignore[operator]  # same kind
            step //= 2
        if isinstance(value, list):
            yield from _smaller_items(value)
        elif isinstance(value, str):
            yield from (value[:n] + "a" + value[n + 1 :] for n, c in enumerate(value) if c != "a")
    elif type(value) is tuple:  # a record: every place in it has a meaning
        yield from (tuple(items) for items in _smaller_items(list(value)))
    elif isinstance(value, dict):
        for key in value:
            yield {k: v for k, v in value.items() if k != key}
        for key, item in value.items():
            yield from ({**value, key: less} for less in _smaller(item))
    elif isinstance(value, set | frozenset):
        yield from (value - {item} for item in value)


def _smaller_items(items: list[Any]) -> Iterator[list[Any]]:
    for index, item in enumerate(items):
        for less in _smaller(item):
            yield [*items[:index], less, *items[index + 1 :]]


def _numbers(value: Any) -> Iterator[Any]:
    if type(value) in (list, tuple):
        for item in value:
            yield from _numbers(item)
    elif isinstance(value, int | float) and not isinstance(value, bool):
        yield value


def _replaced(value: Any, old: Any, new: Any) -> Any:
    if type(value) in (list, tuple):
        return type(value)([_replaced(item, old, new) for item in value])
    return new if type(value) is type(old) and value == old else value


def _simpler(arguments: tuple[Any, ...]) -> Iterator[tuple[Any, ...]]:
    """All candidates for the next step. Equal numbers also change together, to stay equal."""
    yield from _smaller(arguments)
    if all(type(argument) in (int, float, list, tuple) for argument in arguments):
        for number, times in Counter(_numbers(arguments)).items():
            if times > 1:
                for less in _smaller(number):
                    yield _replaced(arguments, number, less)


def compare_functions(
    reference: Callable[..., Any],
    candidate: Callable[..., Any],
    generate: Callable[[random.Random], tuple[Any, ...]],
    *,
    hard: Iterable[tuple[Any, ...]] = (),
    runs: int = 200,
    seed: int = 0,
    equal: Callable[[Any, Any], bool] = operator.eq,
    max_shrinks: int = 1000,
) -> Difference | None:
    """Return ``None`` if no difference was found, else the smallest one.

    ``generate`` makes the tuple of arguments from the seeded generator it is given. The inputs in
    ``hard`` are tried first. Two exceptions are the same when their types are; their messages are
    not compared. The same ``seed`` tries the same inputs.
    """
    if runs < 0 or max_shrinks < 0:
        raise ValueError("runs and max_shrinks must not be negative")

    def look(arguments: tuple[Any, ...]) -> tuple[Outcome, Outcome] | None:
        expected, actual = _outcome(reference, arguments), _outcome(candidate, arguments)
        if expected.error or actual.error:
            same = expected.error is actual.error
        else:
            same = bool(equal(expected.value, actual.value))
        return None if same else (expected, actual)

    def inputs() -> Iterator[tuple[Any, ...]]:
        yield from hard
        pick = random.Random(seed)
        for _ in range(runs):
            yield generate(pick)

    for tried, arguments in enumerate(inputs(), 1):
        if not isinstance(arguments, tuple):
            raise TypeError("an input is the tuple of arguments, also for a single argument")
        found = look(arguments)
        if found is None:
            continue
        smallest, shrinks, better = arguments, 0, True
        while better:
            better = False
            for less in _simpler(smallest):
                if shrinks == max_shrinks:
                    break
                shrinks += 1
                still = look(less)
                if still is not None:
                    smallest, found, better = less, still, True
                    break
        return Difference(smallest, *found, arguments, tried, shrinks)
    return None
