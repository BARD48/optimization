"""Export a table and learn its rows, size and checksum: by reading it again, or on the way."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.documents.carry_facts import baseline, optimized

Row = tuple[object, ...]
HEADER = ("id", "name", "group", "score", "active", "note")


@dataclass(frozen=True)
class Export:
    """An open folder and the rows to write into it."""

    folder: tempfile.TemporaryDirectory[str]
    rows: list[Row]


def _rows(count: int) -> list[Row]:
    return [tuple(record.values()) for record in records(count)]


def _variant(name: str, write: Callable[..., optimized.WriteResult]) -> Variant:
    return Variant(
        name,
        lambda export: write(Path(export.folder.name) / "table.csv", HEADER, export.rows),
        setup=lambda rows: Export(tempfile.TemporaryDirectory(), rows),
        teardown=lambda export: export.folder.cleanup(),
    )


def _facts(result: optimized.WriteResult) -> tuple[int, int, str]:
    return result.rows, result.size, result.sha256


SUITE = Suite(
    technique="documents.carry_facts",
    variants=(
        _variant("write, then read again", baseline.write_rows),
        _variant("facts from the writer", optimized.write_rows),
    ),
    datasets={
        "small": lambda: _rows(500),
        "medium": lambda: _rows(5_000),
        "large": lambda: _rows(25_000),
    },
    equivalent=lambda expected, result: _facts(expected) == _facts(result),
    observe=lambda result: {"rows": result.rows, "bytes": result.size},
    notes="equal checksums mean equal files; both variants write the same rows to disk",
)
