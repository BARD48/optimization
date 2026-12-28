"""Mark the known terms of a glossary in a text."""

from __future__ import annotations

import time

from velopt.bench.data import text as make_text
from velopt.native.word_scan import WordScanner, baseline, optimized


def main() -> None:
    glossary = ["cache", "index", "queue"]
    sentence = "The Cache has no index; its cached entries wait in a queue."
    marked, end = "", 0
    for start, stop, number in WordScanner(glossary, ignore_case=True).find(sentence):
        marked += f"{sentence[end:start]}[{sentence[start:stop]}|{number}]"
        end = stop
    print(marked + sentence[end:])

    long_text = make_text(100_000).encode("ascii", "ignore").decode()
    known = sorted(set(long_text.replace(".", " ").split()))[::7]
    usual, scanner = baseline.WordScanner(known), WordScanner(known)
    begin = time.perf_counter()
    expected = usual.find(long_text)
    middle = time.perf_counter()
    found = scanner.find(long_text)
    done = time.perf_counter()
    print(f"compiled extension installed: {optimized._native is not None}")
    print(f"{len(known)} words, {len(long_text):,} characters, {len(found):,} finds")
    print(f"regex and dictionary: {(middle - begin) * 1000:6.1f} ms")
    print(f"scanner:              {(done - middle) * 1000:6.1f} ms")
    print(f"same finds: {expected == found}")


if __name__ == "__main__":
    main()
