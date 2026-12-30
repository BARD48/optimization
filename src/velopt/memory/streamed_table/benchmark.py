"""Convert, filter and write a CSV table; the output is hashed while it is written."""

from __future__ import annotations

import hashlib
import io
import random
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.memory.streamed_table import baseline, optimized


class HashedOutput(io.RawIOBase):
    """Stands for a file on disk: keeps the checksum and the size of what is written."""

    def __init__(self) -> None:
        super().__init__()
        self.checksum = hashlib.sha256()
        self.size = 0

    def writable(self) -> bool:
        return True

    def write(self, data: Any, /) -> int:
        self.checksum.update(data)
        self.size += len(data)
        return len(data)


def _lines(count: int) -> list[str]:
    """A table whose sheet was once a third longer: the end is empty rows."""
    pick, notes = random.Random(count), words(count + 1, count)
    rows = [
        f'{n},{pick.randrange(1000)},{pick.uniform(0, 500):.2f},"{notes[n]}, {notes[n + 1]}"\n'
        for n in range(count)
    ]
    return ["id,count,price,note\n", *rows, *[",,,\n"] * (count // 3)]


def _change(row: list[Any]) -> list[Any] | None:
    if row[1] < 20:
        return None
    row[2] = round(row[2] * row[1], 2)
    return row


def _use(transform: Callable[..., int]) -> Callable[[list[str]], tuple[int, int, str]]:
    def run(lines: list[str]) -> tuple[int, int, str]:
        output, types = HashedOutput(), {"id": int, "count": int, "price": float}
        with io.TextIOWrapper(io.BufferedWriter(output), "utf-8", newline="") as file:
            rows = transform(iter(lines), file, types, _change)
        return rows, output.size, output.checksum.hexdigest()

    return run


SUITE = Suite(
    technique="memory.streamed_table",
    variants=(
        Variant("whole table", _use(baseline.transform_rows)),
        Variant("row by row", _use(optimized.transform_rows)),
    ),
    datasets={
        "small": lambda: _lines(2000),
        "medium": lambda: _lines(10_000),
        "large": lambda: _lines(40_000),
    },
    observe=lambda result: {"rows": result[0], "output_bytes": result[1]},
    time_is_secondary=True,
    notes="compare the python peak with output_bytes",
)
