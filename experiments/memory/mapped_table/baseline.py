"""The usual way: load the whole table and look rows up in memory."""

from __future__ import annotations

import os
import struct
from collections.abc import Iterable

from experiments.memory.mapped_table.optimized import Row, TableError

_HEADER = struct.Struct("<6sccQQ")


class LoadedTable:
    """All rows of a table file, held in one block. The file is not needed afterwards."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        with open(path, "rb") as stream:
            header = stream.read(_HEADER.size)
            if header[:6] != b"TABLE1" or len(header) < _HEADER.size:
                raise TableError("the file is not a table")
            _, code, _, self.columns, self._rows = _HEADER.unpack(header)
            content = bytearray(os.fstat(stream.fileno()).st_size - _HEADER.size)
            stream.readinto(content)
        self._numbers = memoryview(content).cast(code.decode())
        if len(self._numbers) != self.columns * self._rows:
            raise TableError("the file is not complete")

    def __len__(self) -> int:
        return self._rows

    def rows(self, numbers: Iterable[int]) -> list[Row]:
        """The rows of ``numbers``, in their order."""
        found = []
        for number in numbers:
            if not 0 <= number < self._rows:
                raise IndexError(f"row {number} of a table with {self._rows} rows")
            start = number * self.columns
            found.append(tuple(self._numbers[start : start + self.columns]))
        return found
