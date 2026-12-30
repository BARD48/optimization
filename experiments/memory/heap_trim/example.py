"""The same small result from a large peak, a trimmed one, and none."""

from __future__ import annotations

import zlib

from experiments.memory.heap_trim import in_chunks, run_and_trim, trim_unavailable


def summarise(numbers: list[int]) -> int:
    """Holds one block for each number at the same time."""
    blocks = [number.to_bytes(4, "big") * 500 for number in numbers]
    return sum(map(zlib.crc32, blocks))


def main() -> None:
    numbers = range(10_000)
    print("trimming here:", trim_unavailable() or "possible")
    print("all at once, trimmed:", run_and_trim(lambda: summarise(list(numbers))))
    print("in chunks of 100:    ", sum(map(summarise, in_chunks(numbers, 100))))


if __name__ == "__main__":
    main()
