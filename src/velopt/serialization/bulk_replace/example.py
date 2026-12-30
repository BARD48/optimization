"""Fold a few accented letters for a search key."""

from __future__ import annotations

import time

from velopt.bench.data import text
from velopt.serialization.bulk_replace import baseline, fold_letters, letter_folder

LETTERS = {"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "ß": "ss"}


def main() -> None:
    page = text(60_000)
    table, fold = baseline.letter_folder(LETTERS), letter_folder(LETTERS)
    start = time.perf_counter()
    usual = table(page)
    middle = time.perf_counter()
    folded = fold(page)
    end = time.perf_counter()
    print(f"before: {page[:40]!a}...")  # escaped, so that every terminal can show it
    print(f"after:  {folded[:40]!a}...")
    print(f"{len(page):,} characters, {len(LETTERS)} letters")
    print(f"translation table: {(middle - start) * 1000:6.2f} ms")
    print(f"replace calls:     {(end - middle) * 1000:6.2f} ms, same text: {usual == folded}")
    print(f"a chain is ordered: {fold_letters('abc', {'a': 'b', 'b': 'c'})}")
    print(f"a swap still works: {fold_letters('abc', {'a': 'b', 'b': 'a'})}")


if __name__ == "__main__":
    main()
