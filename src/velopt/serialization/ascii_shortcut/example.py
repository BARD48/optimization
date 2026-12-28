"""Make keys for names, most of which are plain ASCII."""

from __future__ import annotations

import time

from velopt.serialization.ascii_shortcut import baseline, casefold_text, search_text


def main() -> None:
    names = [f"Item No. {number}" for number in range(20_000)] + ["Crème BRÛLÉE", "Straße"] * 500
    start = time.perf_counter()
    usual = [baseline.search_text(name) for name in names]
    middle = time.perf_counter()
    keys = [search_text(name) for name in names]
    end = time.perf_counter()
    print(f"{len(names):,} names, {sum(map(str.isascii, names)):,} of them ASCII")
    print(f"all steps for all: {(middle - start) * 1000:6.1f} ms")
    print(f"with short cut:    {(end - middle) * 1000:6.1f} ms, same keys: {usual == keys}")
    for name in ("HELLO", "Straße", "Crème", "e\u0301"):
        print(f"{name!a}: {casefold_text(name)!a}, for searching {search_text(name)!a}")


if __name__ == "__main__":
    main()
