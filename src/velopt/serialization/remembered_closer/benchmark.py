"""Texts whose openers are never closed, and ordinary ones where every pair is closed."""

from __future__ import annotations

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.serialization.remembered_closer import baseline, optimized


def _unclosed(openers: int) -> str:
    return "[[a " * openers


def _closed(count: int) -> str:
    """Ordinary text: a searched closer is a few characters away. This does not pay."""
    return " ".join(f"{word} `{word}` **{word}**" for word in words(count))


SUITE = Suite(
    technique="serialization.remembered_closer",
    variants=(
        Variant("search at every opener", baseline.scan_markup),
        Variant("remember the closer", optimized.scan_markup),
    ),
    datasets={
        "small": lambda: _unclosed(3_000),
        "medium": lambda: _unclosed(12_000),
        "large": lambda: _unclosed(40_000),
        "closed": lambda: _closed(3_000),
    },
    notes="'closed' has a closer near every opener; there is nothing to remember",
)
