"""Clean a small price list in three steps, with and without handing it over."""

from __future__ import annotations

from typing import Any

from velopt.memory.in_place_edits import AlreadyHandedOver, Owned, apply_edits


def strip_names(table: list[list[Any]]) -> None:
    for row in table:
        row[0] = row[0].strip()


def drop_empty(table: list[list[Any]]) -> None:
    table[:] = [row for row in table if row[0]]


def add_total(table: list[list[Any]]) -> None:
    for row in table:
        row.append(row[1] * row[2])


STEPS = (strip_names, drop_empty, add_total)


def main() -> None:
    prices = [[" pen ", 3, 2], ["", 0, 0], ["ink", 1, 7]]
    print("result:  ", apply_edits(prices, STEPS))
    print("original:", prices)

    mine = Owned(prices)
    edited = apply_edits(mine, STEPS)
    print("handed over, edited itself:", edited is prices, prices)
    try:
        apply_edits(mine, STEPS)
    except AlreadyHandedOver as error:
        print("used again:", error)
    try:
        apply_edits(prices, [lambda table: [row[:1] for row in table]])  # type: ignore[list-item]
    except TypeError as error:
        print("copying step:", error)


if __name__ == "__main__":
    main()
