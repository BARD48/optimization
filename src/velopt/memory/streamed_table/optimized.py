"""CSV in, CSV out, one row in memory.

Reading a table into a list, converting it into a second one and joining the output into one
string holds the table three times, and as Python objects it is many times the size of the file.
Here generators pass each row from the reader through the conversion to the writer.
"""

from __future__ import annotations

import csv
import os
import secrets
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from typing import Any, Protocol

Row = list[Any]


class TextWriter(Protocol):
    def write(self, text: str, /) -> Any: ...


class RowError(ValueError):
    """A row cannot be read, converted or changed. ``row`` counts from 1; the header is row 1."""

    def __init__(self, row: int, reason: str) -> None:
        super().__init__(row, reason)
        self.row = row
        self.reason = reason

    def __str__(self) -> str:
        return f"row {self.row}: {self.reason}"


def _transformed(
    reader: Iterator[Row],
    types: Mapping[str, Callable[[str], Any]],
    change: Callable[[Row], Row | None] | None,
) -> Iterator[Row]:
    number = 0
    try:
        header = next(reader, None)
        if header is None:
            return
        unknown = [name for name in types if name not in header]
        if unknown:
            raise RowError(1, f"there is no column {', '.join(map(repr, unknown))}")
        converters = [(at, name, types[name]) for at, name in enumerate(header) if name in types]
        number = 1
        yield header
        for number, row in enumerate(reader, 2):
            if not any(row):
                continue
            if len(row) != len(header):
                raise RowError(number, f"it has {len(row)} cells, the header {len(header)}")
            for at, name, convert in converters:
                text = row[at]
                try:
                    row[at] = convert(text) if text else None
                except (ValueError, ArithmeticError) as error:
                    raise RowError(number, f"column {name!r}: {error}") from error
            if change is not None:
                try:
                    changed = change(row)
                except (ValueError, ArithmeticError, LookupError) as error:
                    raise RowError(number, f"change failed: {error!r}") from error
                if changed is None:
                    continue
                row = changed
            yield row
    except (csv.Error, UnicodeDecodeError) as error:
        raise RowError(number + 1, str(error)) from error


def transform_rows(
    source: Iterable[str] | str | os.PathLike[str],
    target: TextWriter | str | os.PathLike[str],
    types: Mapping[str, Callable[[str], Any]],
    change: Callable[[Row], Row | None] | None = None,
) -> int:
    """Copy a CSV table from ``source`` to ``target`` and return the number of rows written.

    ``source`` is a path (UTF-8) or anything else that yields lines, ``target`` a path or anything
    with ``write``. ``types`` gives the converter of a column by its name; other columns stay
    text. An empty cell of a converted column becomes ``None``, which is written as an empty cell.
    ``change`` gets each converted row, may edit it in place, and returns a row, or ``None`` to
    leave it out.

    The table is as long as the rows that hold something: a row with only empty cells is skipped,
    because spreadsheets often export the size a sheet once had. The number counts data rows, not
    the header.

    A bad row raises :class:`RowError`. With a path as ``target``, the file appears complete or not
    at all: it is written under a temporary name and renamed at the end, and an older file of that
    name stays as it was after an error. What was written to an object remains there.
    """
    if isinstance(target, str | os.PathLike):
        final = Path(target)
        partial = final.with_name(f".{final.name}.{secrets.token_hex(6)}.part")
        try:
            with open(partial, "x", encoding="utf-8", newline="") as file:
                rows = transform_rows(source, file, types, change)
            os.replace(partial, final)
        except BaseException:
            partial.unlink(missing_ok=True)
            raise
        return rows
    if isinstance(source, str | os.PathLike):
        with open(source, encoding="utf-8", newline="") as lines:
            return transform_rows(lines, target, types, change)
    writer = csv.writer(target, lineterminator="\n")
    written = -1  # the header does not count
    for row in _transformed(csv.reader(source, strict=True), types, change):
        writer.writerow(row)
        written += 1
    return max(written, 0)
