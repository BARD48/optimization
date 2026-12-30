"""Shrink records while they are parsed, not after.

Decoding a large answer builds a dictionary with all members for each of many thousand records,
and only then does the program take the one or two values it needs. The decoder can be given a
function that is called for every object as soon as it is complete. What it returns takes the
object's place, so the full dictionary lives only until the next record.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from typing import Any


class UnknownShape(ValueError):
    """An object matched no kind, and unknown objects were not to be kept."""


@dataclass(frozen=True)
class Kind:
    """A kind of record and what remains of it.

    Recognise it in one of two ways:

    - ``keys``: the object has all of these member names, and no others except ``optional``.
    - ``marker``: ``(name, word)``; the object has the member ``name`` with the string ``word``.

    ``shrink`` gets the object, whose inner records are already shrunk, and returns what takes its
    place. It may raise; the error leaves :func:`loads_shrunk` unchanged.
    """

    shrink: Callable[[dict[str, Any]], Any]
    keys: Collection[str] | None = None
    optional: Collection[str] = ()
    marker: tuple[str, str] | None = None

    def __post_init__(self) -> None:
        if (self.keys is None) == (self.marker is None):
            raise ValueError("a kind is recognised by its keys or by a marker, one of the two")
        if isinstance(self.keys, str) or isinstance(self.optional, str):
            raise TypeError("keys and optional are collections of names, not one name")
        if self.marker is not None and self.optional:
            raise ValueError("optional belongs to keys")


_Shape = tuple[frozenset[str], frozenset[str], Callable[[dict[str, Any]], Any]]


def _tables(kinds: Sequence[Kind]) -> tuple[list[_Shape], str | None, dict[str, Kind]]:
    """Check that no object could be of two kinds, and prepare the look-up."""
    shapes: list[_Shape] = []
    marked: dict[str, Kind] = {}
    member: str | None = None
    for kind in kinds:
        if kind.marker is not None:
            name, word = kind.marker
            if member not in (None, name):
                raise ValueError(f"markers in {member!r} and {name!r}: one object could have both")
            if word in marked:
                raise ValueError(f"two kinds have the marker {word!r}")
            member, marked[word] = name, kind
        else:
            assert kind.keys is not None
            required = frozenset(kind.keys)
            allowed = required | frozenset(kind.optional)
            for other_required, other_allowed, _ in shapes:
                if required | other_required <= allowed & other_allowed:
                    both = sorted(required | other_required)
                    raise ValueError(f"an object with the members {both} would be of two kinds")
            shapes.append((required, allowed, kind.shrink))
    if member is not None and any(member in allowed for _, allowed, _ in shapes):
        raise ValueError(f"the marker member {member!r} is also one of the keys of a kind")
    return shapes, member, marked


def loads_shrunk(
    data: str | bytes | bytearray, kinds: Sequence[Kind], *, unknown: str = "keep"
) -> Any:
    """``json.loads(data)`` in which every object of a known kind is replaced by its shrunk value.

    The result is what decoding everything and then shrinking from the inside out would give.
    ``unknown`` says what happens to an object of no kind: ``"keep"`` leaves the dictionary as it
    is, ``"refuse"`` raises :class:`UnknownShape` (then the outermost object needs a kind too).

    Errors are those of ``json.loads``, of the ``shrink`` functions, ``UnknownShape``, and
    ``ValueError`` for kinds that overlap. Names that are repeated in one object count with their
    last value, as usual; a record inside an overwritten value is still shrunk or refused once.

    Bytes are decoded first and then let go of: if the caller holds no other reference to them,
    they are freed before the parsing starts. The text is held until the end. Thread-safe.
    """
    if unknown not in ("keep", "refuse"):
        raise ValueError('unknown must be "keep" or "refuse"')
    shapes, member, marked = _tables(kinds)
    refuse = unknown == "refuse"

    def shrink(found: dict[str, Any]) -> Any:
        if member is not None:
            word = found.get(member)
            if type(word) is str and (kind := marked.get(word)) is not None:
                return kind.shrink(found)
        names = found.keys()
        for required, allowed, function in shapes:
            if names >= required and names <= allowed:
                return function(found)
        if refuse:
            raise UnknownShape(f"an object with the members {sorted(found)} is of no kind")
        return found

    if not isinstance(data, str):
        data = data.decode(json.detect_encoding(data), "surrogatepass")  # as json.loads does
    return json.loads(data, object_hook=shrink)
