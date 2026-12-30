"""A table of numbers that stays in its file. Rows are read from a mapping when they are asked for.

The operating system loads the pages that are touched and may drop them again. The process does
not hold the table, several processes share the pages, and opening takes no time.
"""

from __future__ import annotations

import mmap
import os
import struct
import sys
from array import array
from collections.abc import Iterable, Sequence
from pathlib import Path
from types import TracebackType
from uuid import uuid4

Row = tuple[float, ...]

#: Magic, type of the numbers, byte order, columns, rows. Its fields read the same everywhere.
_HEADER = struct.Struct("<6sccQQ")
_MAGIC = b"TABLE1"
_ORDER = b"<" if sys.byteorder == "little" else b">"


class TableError(ValueError):
    """The file is not a table, is not complete, or was written with another byte order."""


def write_table(
    path: str | os.PathLike[str],
    rows: Iterable[Sequence[float]],
    columns: int,
    *,
    double: bool = False,
) -> int:
    """Write rows of 32 bit (or ``double``: 64 bit) floats. Returns how many there were.

    The numbers are stored in the byte order of this machine. The file appears complete or not at
    all. ``ValueError`` for a row of another length.
    """
    if columns < 1:
        raise ValueError("a table needs at least one column")
    path, code = Path(path), "d" if double else "f"
    work = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    count = 0
    try:
        with open(work, "xb") as stream:
            stream.write(bytes(_HEADER.size))
            for row in rows:
                if len(row) != columns:
                    raise ValueError(f"row {count} has {len(row)} numbers, not {columns}")
                array(code, row).tofile(stream)
                count += 1
            stream.seek(0)
            stream.write(_HEADER.pack(_MAGIC, code.encode(), _ORDER, columns, count))
        os.replace(work, path)
    finally:
        work.unlink(missing_ok=True)
    return count


class MappedTable:
    """Rows by number, from a file of :func:`write_table`. Use it in a ``with`` block.

    Header and size of the file are checked when it is opened; :class:`TableError` if they do not
    fit. Rows are returned as tuples, which are copies: nothing refers to the file afterwards, so
    :meth:`close` can always let it go. Rows may be read from several threads.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        with open(path, "rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            if size < _HEADER.size:
                raise TableError("the file is too short for a table")
            magic, code, order, columns, rows = _HEADER.unpack(stream.read(_HEADER.size))
            if magic != _MAGIC or code not in (b"f", b"d") or columns < 1:
                raise TableError("the file is not a table")
            if order != _ORDER:
                raise TableError("the table was written on a machine with another byte order")
            self._code = code.decode()
            self._width = columns * array(self._code).itemsize
            expected = _HEADER.size + rows * self._width
            if size != expected:
                raise TableError(f"the file has {size} bytes, its header says {expected}")
            self.columns: int = columns
            self._rows: int = rows
            self._map = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)

    def __len__(self) -> int:
        return self._rows

    def __getitem__(self, number: int) -> Row:
        """One row. ``IndexError`` outside the table, also for negative numbers. ``ValueError``
        after :meth:`close`."""
        if self._map.closed:
            raise ValueError("this table is closed")
        if not 0 <= number < self._rows:
            raise IndexError(f"row {number} of a table with {self._rows} rows")
        start = _HEADER.size + number * self._width
        return tuple(array(self._code, self._map[start : start + self._width]))

    def rows(self, numbers: Iterable[int]) -> list[Row]:
        """The rows of ``numbers``, in their order. A number that is repeated is read once."""
        wanted = list(numbers)
        found = {number: self[number] for number in sorted(set(wanted))}
        return [found[number] for number in wanted]

    def close(self) -> None:
        """Release the file; Windows then allows to delete or replace it. May be called again."""
        self._map.close()

    def __enter__(self) -> MappedTable:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()
