"""The usual way: join the parts to one text, with the tenant in front if somebody remembers it."""

from __future__ import annotations

from collections.abc import Callable, Mapping, MutableMapping
from typing import Any, Generic, TypeVar

V = TypeVar("V")


def joined_key(scope: Mapping[str, object], *parts: object) -> str:
    """The tenant and the parts, separated by colons. The rest of the scope is forgotten."""
    return ":".join(str(part) for part in (scope["tenant"], *parts))


class JoinedCache(Generic[V]):
    """The interface of ``ScopedCache`` with joined keys."""

    def __init__(
        self, store: MutableMapping[str, V], *, current: Callable[[], Mapping[str, object]]
    ) -> None:
        self._store = store
        self._current = current

    def key(self, key: object) -> str:
        parts = key if isinstance(key, tuple) else (key,)
        return joined_key(self._current(), *parts)

    def get(self, key: object, default: Any = None) -> V | Any:
        return self._store.get(self.key(key), default)

    def set(self, key: object, value: V) -> None:
        self._store[self.key(key)] = value
