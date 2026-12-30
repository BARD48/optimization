"""Keys for names that are all, mostly, or never ASCII."""

from __future__ import annotations

from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.serialization.ascii_shortcut import baseline, optimized

Keys = list[tuple[str, str]]


def _names(count: int, share_ascii: float) -> list[str]:
    """Names of three words. The given share of them is ASCII, spread evenly."""
    pool = words(count * 3)
    names = [" ".join(pool[start : start + 3]).title() for start in range(0, len(pool), 3)]
    return [
        name.encode("ascii", "replace").decode()
        if (n * share_ascii) % 1 < share_ascii
        else f"{name}é"
        for n, name in enumerate(names)
    ]


def _keys(casefold: Callable[[str], str], search: Callable[[str], str]) -> Callable[..., Keys]:
    return lambda names: [(casefold(name), search(name)) for name in names]


SUITE = Suite(
    technique="serialization.ascii_shortcut",
    variants=(
        Variant("all steps", _keys(baseline.casefold_text, baseline.search_text)),
        Variant("ASCII short cut", _keys(optimized.casefold_text, optimized.search_text)),
    ),
    datasets={
        "small": lambda: _names(1_000, 0.9),
        "medium": lambda: _names(10_000, 0.9),
        "large": lambda: _names(60_000, 0.9),
        "no ascii": lambda: _names(10_000, 0),
    },
    notes="nine names in ten are ASCII, except in 'no ascii', where the short cut never applies",
)
