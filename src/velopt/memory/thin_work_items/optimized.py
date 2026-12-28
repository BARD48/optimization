"""Small stand-ins for large objects that wait in a queue."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any


class UndeclaredField(LookupError):
    """A worker asked for a field that was not kept for it.

    Not an ``AttributeError`` or ``KeyError`` on purpose: ``getattr`` with a default, ``hasattr``
    and most ``except`` clauses would swallow those, and the worker would go on without the data.
    """


class ThinItem:
    """The declared fields of one object, and its ``position`` in the input. Made by :func:`thin`.

    Fields are read as attributes or by key, so a worker written for objects and one written for
    dictionaries both run unchanged. Read-only, and picklable for queues between processes.
    """

    __slots__ = ("_fields", "_values", "position")

    def __init__(self, position: int, fields: tuple[str, ...], values: tuple[Any, ...]) -> None:
        self.position = position
        self._fields = fields
        self._values = values

    def __getitem__(self, field: str) -> Any:
        try:
            return self._values[self._fields.index(field)]
        except ValueError:
            kept = ", ".join(self._fields)
            raise UndeclaredField(
                f"the worker reads {field!r}, but only these fields were kept: {kept}"
            ) from None

    def __getattr__(self, field: str) -> Any:
        if field.startswith("_"):  # Python looking for a protocol, such as copying
            raise AttributeError(field)
        return self[field]

    def __repr__(self) -> str:
        pairs = zip(self._fields, self._values, strict=True)
        return f"ThinItem({self.position}, {', '.join(f'{k}={v!r}' for k, v in pairs)})"


def thin(items: Iterable[Any], fields: Iterable[str]) -> list[ThinItem]:
    """Return one :class:`ThinItem` for each item, in order, with only ``fields`` kept.

    An item is a mapping or an object with attributes. ``items`` may be a generator: each item is
    then free to go as soon as its fields were read. An item that lacks a field raises
    ``ValueError`` with its position, here and not later in the worker.

    The values are not copied. A field that refers to the whole object keeps it alive.
    """
    kept = tuple(fields)
    if not kept or len(set(kept)) != len(kept):
        raise ValueError("declare at least one field, each of them once")
    for field in kept:
        if field.startswith("_") or field == "position":
            raise ValueError(
                f"{field!r} cannot be a field: names with '_' and 'position' are taken"
            )
    result = []
    for position, item in enumerate(items):
        try:
            if isinstance(item, Mapping):
                values = tuple([item[field] for field in kept])
            else:
                values = tuple([getattr(item, field) for field in kept])
        except (AttributeError, KeyError) as error:
            raise ValueError(f"item {position} lacks a declared field: {error}") from error
        result.append(ThinItem(position, kept, values))
    return result
