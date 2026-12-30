"""Load a table and run eight small steps over it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.memory.in_place_edits import baseline, optimized

COLUMNS = 12
Table = list[list[Any]]


def _lines(rows: int) -> list[str]:
    cells = words(rows * COLUMNS, rows)
    return [
        ",".join([str(row), *cells[row * COLUMNS : (row + 1) * COLUMNS - 1]]) for row in range(rows)
    ]


def _load(lines: list[str]) -> Table:
    return [line.split(",") for line in lines]


def _numbers(table: Table) -> None:
    for row in table:
        row[0] = int(row[0])


def _upper(column: int) -> Callable[[Table], None]:
    def step(table: Table) -> None:
        for row in table:
            row[column] = row[column].upper()

    return step


def _join(table: Table) -> None:
    for row in table:
        row[1] = f"{row[1]} {row.pop()}"


def _drop(table: Table) -> None:
    table[:] = [row for row in table if row[0] % 10]


STEPS = (_numbers, *(_upper(column) for column in range(2, 7)), _join, _drop)


SUITE = Suite(
    technique="memory.in_place_edits",
    variants=(
        Variant("copy for each step", lambda lines: baseline.apply_edits(_load(lines), STEPS)),
        Variant("one copy", lambda lines: optimized.apply_edits(_load(lines), STEPS)),
        Variant(
            "handed over",
            lambda lines: optimized.apply_edits(optimized.Owned(_load(lines)), STEPS),
        ),
    ),
    datasets={
        "small": lambda: _lines(1000),
        "medium": lambda: _lines(10_000),
        "large": lambda: _lines(30_000),
    },
    notes="each run loads the table first, because a table handed over can be used only once",
)
