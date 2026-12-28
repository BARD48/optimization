"""Keep what was made from a version that cannot change any more.

A published version has one content for ever, so its expanded form needs no expiry and no
invalidation. Two things must hold: nobody may change the shared object, and "for ever" must be
true. The first is ensured by handing out read-only objects, the second is checked at each call.
"""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable, Mapping
from collections.abc import Set as AbstractSet
from types import MappingProxyType
from typing import Any


class VersionConflict(ValueError):
    """A published version was seen with another content than before."""


def freeze(value: Any) -> Any:
    """A read-only copy: dictionaries become proxies, lists tuples, and sets frozen sets.

    Raises :class:`TypeError` for objects of other types, whose changes could not be prevented.
    """
    if value is None or isinstance(value, str | bytes | int | float):
        return value
    if isinstance(value, Mapping):
        return MappingProxyType({name: freeze(item) for name, item in value.items()})
    if isinstance(value, list | tuple):
        return tuple([freeze(item) for item in value])
    if isinstance(value, AbstractSet):
        return frozenset(value)
    raise TypeError(f"a {type(value).__name__} cannot be made read-only")


def thaw(value: Any) -> Any:
    """A copy of a frozen value that its owner may change: with dictionaries, lists and sets."""
    if isinstance(value, Mapping):
        return {name: thaw(item) for name, item in value.items()}
    if isinstance(value, tuple):
        return [thaw(item) for item in value]
    return set(value) if isinstance(value, frozenset) else value


class VersionedCache:
    """The results of ``expand(content)`` for published versions, at most ``max_entries`` of them.

    There is no expiry: an entry leaves only when it was not used for the longest time and room is
    needed. Drafts are expanded at each call and never kept. Every result is read-only, see
    :func:`freeze`; :func:`thaw` gives a copy that can be changed. Thread-safe; two threads that
    ask for a new version at the same time both expand it.
    """

    def __init__(self, expand: Callable[[str | bytes], Any], *, max_entries: int = 256) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._expand = expand
        self._max_entries = max_entries
        self._lock = threading.RLock()
        self._entries: OrderedDict[tuple[Hashable, Hashable], tuple[bytes, Any]] = OrderedDict()

    def get(
        self, name: Hashable, version: Hashable, content: str | bytes, *, published: bool
    ) -> Any:
        """The expanded ``content`` of ``version`` of ``name``, read-only.

        Raises :class:`VersionConflict` if this version is known as published with another content:
        then either the version was changed after all, or two things have the same name.
        """
        if not published:
            return freeze(self._expand(content))
        key, digest = (name, version), _digest(content)
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None:
                self._entries.move_to_end(key)
        if entry is None:
            made = freeze(self._expand(content))
            with self._lock:
                entry = self._entries.setdefault(key, (digest, made))
                if len(self._entries) > self._max_entries:
                    self._entries.popitem(last=False)
        if entry[0] != digest:
            raise VersionConflict(
                f"version {version!r} of {name!r} has another content than before"
            )
        return entry[1]

    def __len__(self) -> int:
        return len(self._entries)


def _digest(content: str | bytes) -> bytes:
    if isinstance(content, str):
        return hashlib.sha256(b"s" + content.encode("utf-8", "surrogatepass")).digest()
    return hashlib.sha256(b"b" + content).digest()
