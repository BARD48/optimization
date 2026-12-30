"""The usual way: the test set names identifiers, and answers are checked against them."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping


def count_hits(expected: Iterable[tuple[str, str]], answers: Mapping[str, Collection[str]]) -> int:
    """How many pairs of (case, identifier) are answered. Right while identifiers stay."""
    return sum(identifier in answers.get(case, ()) for case, identifier in expected)
