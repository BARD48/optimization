"""The usual way: every part of a program writes numbers in the manner that was at hand."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from itertools import cycle

#: All of these read back to the same float, and no two of them agree on the text.
HABITS: tuple[Callable[[float], str], ...] = (
    str,
    lambda value: f"{value:.17g}",
    lambda value: format(value, ".16e"),
)


def format_number(value: float, habit: int = 0) -> str:
    """Write a value with one of the habits."""
    return HABITS[habit](value)


def format_numbers(values: Iterable[float]) -> list[str]:
    """Write each value with the next habit, as parts of a program that never agreed on one."""
    return [habit(value) for value, habit in zip(values, cycle(HABITS), strict=False)]
