"""Let the database cut named keys out of a JSON column.

A list view shows a title and a state. Fetching the document for that copies all of it into Python
and builds an object for everything inside. Here the database reads the document and hands over the
named values, and the reader notices at once when it asks for a key that was not fetched.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

_MOST_KEYS = 60  # one bit per key in a 64 bit integer says whether it is missing


class NotSelected(LookupError):
    """The reader asked for a key that is not in the list that was fetched.

    Not a ``KeyError`` on purpose: ``get`` and ``in`` would take that for "missing" and hide it.
    """


class Projection(Mapping[str, Any]):
    """Some keys of a document. Read-only.

    A key that was fetched behaves as in the document: present, perhaps ``None``, or missing. Any
    other key raises :class:`NotSelected`, also through ``get`` and ``in``.
    """

    __slots__ = ("_selected", "_values")

    def __init__(self, selected: frozenset[str], values: dict[str, Any]) -> None:
        self._selected = selected
        self._values = values

    def __getitem__(self, key: str) -> Any:
        if key not in self._selected:
            raise NotSelected(f"{key!r} was not fetched, only {sorted(self._selected)}")
        return self._values[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __repr__(self) -> str:
        return f"Projection({self._values!r})"


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def _path(key: str) -> str:
    # JSON may write other characters as escapes, which older SQLite versions do not recognise.
    if not (key.isascii() and key.isprintable()) or not key or '"' in key or "\\" in key:
        raise ValueError(f"only printable ASCII keys without quotes or backslashes, not {key!r}")
    return f'$."{key}"'


def select_json_keys(
    connection: sqlite3.Connection,
    table: str,
    column: str,
    keys: Sequence[str],
    *,
    key: str = "id",
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
) -> list[tuple[Any, Projection | None]]:
    """``(key, projection)`` for the rows of ``table`` that meet ``where``, sorted by ``key``.

    ``column`` holds JSON text and ``keys`` are names at the top level of the documents. A NULL
    document gives ``None``; one that is no object has none of the keys. ``where`` is SQL written
    in the program, never text from a user; values go in as ``:name`` through ``parameters``.

    Raises ``ValueError`` for bad names, for no or more than 60 keys, and for keys that are not
    printable ASCII; ``sqlite3.OperationalError`` when a document is not valid JSON.
    """
    wanted = list(dict.fromkeys(keys))
    if not 1 <= len(wanted) <= _MOST_KEYS:
        raise ValueError(f"between 1 and {_MOST_KEYS} keys")
    source, document = _quoted(table), f"{_quoted(table)}.{_quoted(column)}"
    paths = {f"velopt_{place}": _path(name) for place, name in enumerate(wanted)}
    missing = " | ".join(
        f"((json_type({document}, :{mark}) IS NULL) << {place})" for place, mark in enumerate(paths)
    )
    marks = [f":{mark}" for mark in paths]
    # With two paths or more the answer is an array in JSON, so that every type survives.
    found = f"json_extract({document}, {', '.join(marks * 2 if len(marks) == 1 else marks)})"
    cursor = connection.execute(
        f"SELECT {source}.{_quoted(key)}, {found}, {missing} FROM {source} WHERE {where} "
        f"ORDER BY {source}.{_quoted(key)}",
        {**(parameters or {}), **paths},
    )
    selected = frozenset(wanted)
    rows: list[tuple[Any, Projection | None]] = []
    for row_key, values, absent in cursor:
        projection = None
        if values is not None:
            pairs = enumerate(zip(wanted, json.loads(values), strict=False))
            present = {name: value for place, (name, value) in pairs if not absent >> place & 1}
            projection = Projection(selected, present)
        rows.append((row_key, projection))
    return rows
