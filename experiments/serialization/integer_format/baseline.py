"""The usual way: the formatter of the language."""

from __future__ import annotations

from collections.abc import Iterable


def format_each(values: Iterable[float], places: int = 6) -> list[str]:
    """Correct for every value: it rounds the exact value of the float, ties to even."""
    spec = f".{places}f"
    return [format(value, spec) for value in values]
