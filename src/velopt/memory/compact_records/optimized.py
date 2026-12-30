"""A read-only sequence of records that keeps their encoded bytes instead of their objects.

A record made of dictionaries, lists and strings is a dozen Python objects, each with its own
header, and a dictionary has spare room besides. The same record encoded is one run of bytes.
All records lie behind each other in one buffer, with a table of where each one ends.

The encoding is ``pickle``, because it gives back every built-in type exactly. Its danger is
loading bytes that somebody else made; here the bytes are made and read by the same object and
never leave it.
"""

from __future__ import annotations

import pickle
from array import array
from collections.abc import Iterable, Iterator, Sequence
from itertools import pairwise
from typing import Any, overload


class RecordError(ValueError):
    """A record holds something that cannot be encoded, such as an open file or a lambda."""


class CompactRecords(Sequence[Any]):
    """Records by position. Every read decodes the record anew and returns a fresh object.

    Changing a record you read therefore changes nothing in the container. Safe to read from
    several threads.
    """

    __slots__ = ("_data", "_ends")

    def __init__(self, records: Iterable[Any]) -> None:
        self._data = bytearray()
        self._ends = array("Q", [0])
        for position, record in enumerate(records):
            try:
                self._data += pickle.dumps(record, protocol=5)
            except Exception as error:  # which one it is depends on the object that refuses
                raise RecordError(f"record {position} cannot be encoded: {error}") from error
            self._ends.append(len(self._data))

    @property
    def nbytes(self) -> int:
        """Bytes of the encoded records and of the table of their ends."""
        return len(self._data) + len(self._ends) * self._ends.itemsize

    def __len__(self) -> int:
        return len(self._ends) - 1

    @overload
    def __getitem__(self, position: int) -> Any: ...
    @overload
    def __getitem__(self, position: slice) -> list[Any]: ...
    def __getitem__(self, position: int | slice) -> Any:
        """Decode one record, or a list of them for a slice."""
        if isinstance(position, slice):
            return [self[at] for at in range(*position.indices(len(self)))]
        at = position + len(self) if position < 0 else position
        if not 0 <= at < len(self):
            raise IndexError(f"there is no record {position} among {len(self)}")
        return pickle.loads(memoryview(self._data)[self._ends[at] : self._ends[at + 1]])

    def __iter__(self) -> Iterator[Any]:
        """Decode one record after the other; only the current one is alive."""
        view = memoryview(self._data)
        return (pickle.loads(view[start:end]) for start, end in pairwise(self._ends))
