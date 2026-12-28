"""A few rows, some of them repeated, from tables of growing size; and once every row of one.

Opening or loading the table is part of each run. The file is in the cache of the operating system
by then, so what a first access to a slow disk costs is not shown.
"""

from __future__ import annotations

import random
import shutil
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from experiments.memory.mapped_table import baseline, optimized
from velopt.bench import Suite, Variant

COLUMNS = 64


@dataclass(frozen=True)
class Task:
    rows: int
    numbers: list[int]


@dataclass(frozen=True)
class Prepared:
    folder: Path
    numbers: list[int]

    @property
    def path(self) -> Path:
        return self.folder / "numbers.table"


def lookups(rows: int, count: int) -> Task:
    """``count`` numbers, of which about half fall on a few popular rows."""
    pick = random.Random(rows)
    popular = [pick.randrange(rows) for _ in range(5)]
    numbers = [pick.choice(popular) for _ in range(count // 2)]
    numbers += [pick.randrange(rows) for _ in range(count - len(numbers))]
    pick.shuffle(numbers)
    return Task(rows, numbers)


def _setup(task: Task) -> Prepared:
    pick = random.Random(1)
    block = [[pick.random() for _ in range(COLUMNS)] for _ in range(97)]

    def content() -> Iterator[list[float]]:
        for number in range(task.rows):
            yield block[number % 97]

    prepared = Prepared(Path(tempfile.mkdtemp()), task.numbers)
    optimized.write_table(prepared.path, content(), COLUMNS)
    return prepared


def _loaded(prepared: Prepared) -> list[tuple[float, ...]]:
    return baseline.LoadedTable(prepared.path).rows(prepared.numbers)


def _mapped(prepared: Prepared) -> list[tuple[float, ...]]:
    with optimized.MappedTable(prepared.path) as table:
        return table.rows(prepared.numbers)


def _variant(name: str, run: Callable[[Prepared], list[tuple[float, ...]]]) -> Variant:
    return Variant(name, run, _setup, lambda prepared: shutil.rmtree(prepared.folder))


SUITE = Suite(
    technique="memory.mapped_table",
    variants=(_variant("load the table", _loaded), _variant("map the file", _mapped)),
    datasets={
        "small": lambda: lookups(5000, 100),
        "medium": lambda: lookups(50_000, 500),
        "large": lambda: lookups(200_000, 2000),
        "every row": lambda: Task(20_000, list(range(20_000))),
    },
    notes="the file is cached by the system, so a first access to a disk is not part of the time",
)
