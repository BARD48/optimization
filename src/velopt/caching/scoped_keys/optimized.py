"""Cache keys that always name their scope and never mean two things.

``f"{a}:{b}"`` is the same text for ("a", "b:c") and ("a:b", "c"), and it is up to every caller to
remember the tenant, the permissions and the settings the value depends on. Here each part of a key
is written with its type and length, and the cache itself adds the scope of the current request.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, MutableMapping, Sequence
from collections.abc import Set as AbstractSet
from typing import Any, Generic, TypeVar

V = TypeVar("V")


class NoScope(LookupError):
    """There is no complete scope, so it is unknown whose value would be read or written."""


def _encode(value: object) -> str:
    """One value as a text that no other value has. No result is the beginning of another one."""
    if isinstance(value, str):
        plain = value if type(value) is str else str.__str__(value)  # an enum may print otherwise
        return f"s{len(plain)}:{plain}"
    if value is None:
        return "N"
    if isinstance(value, bool):
        return "T" if value else "F"
    if isinstance(value, int):
        return f"i{int.__format__(value, 'x')};"
    if isinstance(value, float):
        return f"f{float.__repr__(value)};"
    if isinstance(value, bytes | bytearray):
        return f"b{len(value)}:{value.decode('latin-1')}"
    if isinstance(value, list | tuple):
        parts = [_encode(item) for item in value]
        return f"{'l' if isinstance(value, list) else 't'}{len(parts)}:{''.join(parts)}"
    if isinstance(value, AbstractSet):
        parts = sorted([_encode(item) for item in value])
        return f"u{len(parts)}:{''.join(parts)}"
    if isinstance(value, Mapping):
        parts = sorted([_encode(key) + _encode(item) for key, item in value.items()])
        return f"m{len(parts)}:{''.join(parts)}"
    raise TypeError(f"a key cannot hold a {type(value).__name__}")


def scoped_key(scope: Mapping[str, object], *parts: object) -> bytes:
    """A key made of ``scope`` and ``parts``. Different arguments always give different keys.

    Allowed are ``None``, ``bool``, ``int``, ``float``, ``str``, ``bytes``, and lists, tuples, sets
    and mappings of them. ``1``, ``1.0``, ``"1"`` and ``True`` are four different things here. The
    order of a mapping or a set does not matter. Raises :class:`NoScope` for an empty scope or one
    with a field that is ``None``, and :class:`TypeError` for a value of another type.
    """
    if not scope:
        raise NoScope("the scope is empty")
    unknown = [name for name, value in scope.items() if value is None]
    if unknown:
        raise NoScope(f"the scope does not say: {', '.join(unknown)}")
    return (_encode(scope) + _encode(parts)).encode("utf-8", "surrogatepass")


class ScopedCache(Generic[V]):
    """A view of ``store`` in which each request sees only the values of its own scope.

    ``current()`` returns the scope of the request that is running, usually from a
    :class:`contextvars.ContextVar`. It must have exactly the ``fields`` named here; without a
    scope, with a missing or a further field, or with ``None`` in one, every method raises
    :class:`NoScope`. So a new condition cannot be added to the scope and be forgotten in the keys.

    ``store`` is any mapping with ``bytes`` keys. This class holds no state of its own, so it is as
    thread-safe as the store.
    """

    def __init__(
        self,
        store: MutableMapping[bytes, V],
        *,
        fields: Sequence[str],
        current: Callable[[], Mapping[str, object] | None],
    ) -> None:
        if not fields or len(set(fields)) != len(fields):
            raise ValueError("fields must be names, at least one, none twice")
        self._store = store
        self._fields = frozenset(fields)
        self._current = current

    def key(self, key: object) -> bytes:
        """What ``store`` is asked for: the current scope and ``key``."""
        scope = self._current()
        if scope is None:
            raise NoScope("no scope is set")
        if scope.keys() != self._fields:
            wrong = ", ".join(sorted(self._fields.symmetric_difference(scope.keys())))
            raise NoScope(f"the scope and the declared fields differ in: {wrong}")
        return scoped_key(scope, key)

    def get(self, key: object, default: Any = None) -> V | Any:
        return self._store.get(self.key(key), default)

    def set(self, key: object, value: V) -> None:
        self._store[self.key(key)] = value

    def pop(self, key: object, default: Any = None) -> V | Any:
        return self._store.pop(self.key(key), default)
