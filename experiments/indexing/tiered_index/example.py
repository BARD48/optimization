"""A partition grows and shrinks, and its structure follows."""

from __future__ import annotations

from experiments.indexing.tiered_index import TieredIndex


def main() -> None:
    index = TieredIndex(small=4, large=100)

    def report(what: str) -> None:
        found = index.between("orders", 0, 2)
        print(
            f"{what:28} tier={index.tier('orders')!s:6} moves={index.moves}  keys 0 and 1: {found}"
        )

    report("empty")
    for number in range(201):
        index.add("orders", number * 7 % 50, number)
        if number in (3, 4, 100):
            report(f"{number + 1} entries")
    for number in range(200, 48, -1):
        index.remove("orders", number * 7 % 50, number)
        if number in (51, 50, 49):
            report(f"down to {number} entries")


if __name__ == "__main__":
    main()
