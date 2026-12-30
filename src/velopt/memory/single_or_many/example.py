"""Index words by the lines they occur in: most words occur once."""

from __future__ import annotations

from velopt.bench.data import words
from velopt.memory._held import held_bytes
from velopt.memory.single_or_many import OneOrMany
from velopt.memory.single_or_many.baseline import DictOfLists


def main() -> None:
    text = [a + b for a, b in zip(words(4000, 1), words(4000, 2), strict=True)]
    pairs = [(word, number) for number, word in enumerate(text)]
    compact, lists = OneOrMany(pairs), DictOfLists(pairs)
    lone = sum(len(numbers) == 1 for _, numbers in compact.items())
    print(f"{len(compact):,} words, {lone:,} of them occur once")
    print(f"a list for every key: {held_bytes(lists):>9,} bytes")
    print(f"one or many:          {held_bytes(compact):>9,} bytes")
    print("same answers:", list(compact.items()) == list(lists.items()))

    seats = OneOrMany([("anna", (4, 1)), ("ben", (2, 2)), ("ben", (2, 3))])
    print("values that are tuples:", seats["anna"], seats["ben"], seats.get("cem"))


if __name__ == "__main__":
    main()
