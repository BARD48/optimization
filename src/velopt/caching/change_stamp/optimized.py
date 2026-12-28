"""Reload a value only when the stamp of its source has changed.

The stamp is made of a few small columns, such as the key and a version number, that change with
every relevant change. Reading them is much cheaper than reading the rows. The weak point is a
column that nobody thought of, so each column must be declared: covered by the stamp, or ignored.
"""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable, Collection, Iterable, Sequence
from typing import Generic, TypeVar

T = TypeVar("T")


class UncoveredColumn(ValueError):
    """The source has a column that is neither covered by the stamp nor declared as ignored."""


def stamp_of(
    rows: Iterable[Sequence[object]],
    *,
    columns: Collection[str],
    covered: Sequence[str],
    ignored: Collection[str] = (),
) -> str:
    """A text that changes when a row is added, removed or changed in a ``covered`` column.

    ``rows`` holds the values of the ``covered`` columns, in this order; the order of the rows does
    not matter. ``columns`` are all columns the source has **now**: one that is neither covered nor
    ignored raises :class:`UncoveredColumn`, so a column added later cannot change unnoticed. Put
    into ``ignored`` what does not matter, and what never changes without a covered column.

    Values are compared by their ``repr``, which fits numbers, text, bytes, dates and identifiers.
    Pure and thread-safe.
    """
    unknown = set(columns) - set(covered) - set(ignored)
    if unknown:
        raise UncoveredColumn(f"neither covered nor ignored: {', '.join(sorted(unknown))}")
    absent = set(covered) - set(columns)
    if absent or not covered:
        raise ValueError(f"covered columns that do not exist: {', '.join(sorted(absent)) or '-'}")
    width = len(covered)
    lines = []
    for row in rows:
        if len(row) != width:
            raise ValueError(f"a row has {len(row)} values for {width} covered columns")
        lines.append(repr(tuple(row)))
    lines.sort()
    digest = hashlib.sha256(repr(tuple(covered)).encode())
    # The length in front keeps two rows from looking like one.
    digest.update(
        "".join([f"{len(line)}:{line}" for line in lines]).encode("utf-8", "backslashreplace")
    )
    return digest.hexdigest()


class StampedValue(Generic[T]):
    """A value that is loaded again when, and only when, the stamp of its source is different.

    ``read_stamp()`` is cheap and runs at each :meth:`get`. ``load()`` returns the stamp **and** the
    value, both from one snapshot of the source, for example one read-only transaction. If that is
    not possible, read the stamp first and the rows after it: a change in between then costs one
    more load. The other way round it would be missed.

    Thread-safe: one thread at a time checks and loads, the others wait. If ``read_stamp`` or
    ``load`` raises, the caller gets the exception and the old value stays for the next check.
    """

    def __init__(self, read_stamp: Callable[[], str], load: Callable[[], tuple[str, T]]) -> None:
        self._read_stamp = read_stamp
        self._load = load
        self._lock = threading.Lock()
        self._held: tuple[str, T] | None = None
        #: How often ``load`` was called.
        self.loads = 0

    def get(self) -> T:
        """The value that belongs to the source's present stamp."""
        with self._lock:
            if self._held is not None and self._read_stamp() == self._held[0]:
                return self._held[1]
            self.loads += 1
            # The stamp to compare with is the one that belongs to the value, not the one just
            # read: the source may have changed between the two.
            self._held = self._load()
            return self._held[1]

    def forget(self) -> None:
        """Load at the next :meth:`get`, whatever the stamp says."""
        with self._lock:
            self._held = None
