"""A translation table against a few replace calls, on short names and on long pages."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from velopt.bench import Suite, Variant
from velopt.bench.data import text, words
from velopt.serialization.bulk_replace import baseline, optimized

FEW = {"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "é": "e", "ñ": "n"}
Case = tuple[list[str], Mapping[str, str]]
Folder = Callable[[Mapping[str, str]], Callable[[str], str]]


def _fold(folder: Folder) -> Callable[[Case], list[str]]:
    def run(case: Case) -> list[str]:
        texts, letters = case
        fold = folder(letters)
        return [fold(part) for part in texts]

    return run


def _one_at_a_time(letters: Mapping[str, str]) -> Callable[[str], str]:
    """``replace`` for each letter, however many there are, to show where it stops to pay."""

    def fold(part: str) -> str:
        for letter, new in letters.items():
            part = part.replace(letter, new)
        return part

    return fold


def _many_letters() -> Case:
    letters = {chr(code): "x" for code in range(0x400, 0x600)}
    return words(20_000), {**FEW, **letters}


SUITE = Suite(
    technique="serialization.bulk_replace",
    variants=(
        Variant("translate", _fold(baseline.letter_folder)),
        Variant("replace, or translate", _fold(optimized.letter_folder)),
        Variant("always replace", _fold(_one_at_a_time)),
    ),
    datasets={
        "small": lambda: ([text(60, seed) for seed in range(20)], FEW),
        "medium": lambda: ([text(200, seed) for seed in range(100)], FEW),
        "large": lambda: ([text(200_000)], FEW),
        "words": lambda: (words(10_000), FEW),
        "many letters": _many_letters,
    },
    notes="'words' holds single words; 'many letters' has several hundred letters to replace",
)
