"""Known words in ASCII text and in text with other letters."""

from __future__ import annotations

from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.native.word_scan import baseline, optimized

#: The words, and the text to search.
Case = tuple[list[str], str]
Finds = list[tuple[int, int, int]]


def _case(count: int, *, ascii_only: bool, every: int = 9) -> Case:
    searched = text(count)
    if ascii_only:
        searched = searched.encode("ascii", "ignore").decode()
    return sorted(set(searched.replace(".", " ").split()))[::every], searched


def _regex(case: Case) -> Callable[[], Finds]:
    words, searched = case
    scanner = baseline.WordScanner(words)
    return lambda: scanner.find(searched)


def _scanner(case: Case) -> Callable[[], Finds]:
    words, searched = case
    scanner = optimized.WordScanner(words)
    return lambda: scanner.find(searched)


def _run(find: Callable[[], Finds]) -> Finds:
    return find()


def _no_extension() -> str | None:
    if optimized._native is not None:
        return None
    return "the compiled extension velopt._native is not installed"


SUITE = Suite(
    technique="native.word_scan",
    variants=(
        Variant("regex and dictionary", _run, setup=_regex),
        Variant("scanner", _run, setup=_scanner, unavailable=_no_extension),
    ),
    datasets={
        "small": lambda: _case(10_000, ascii_only=True),
        "medium": lambda: _case(100_000, ascii_only=True),
        "large": lambda: _case(600_000, ascii_only=True),
        "many_finds": lambda: _case(100_000, ascii_only=True, every=1),
        "other_letters": lambda: _case(100_000, ascii_only=False),
    },
    observe=lambda found: {"finds": len(found)},
    notes="'other_letters' is not ASCII, so the scanner uses Python's regular expressions",
)
