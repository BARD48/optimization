"""A few overrides on top of large shared settings, without a copy of the settings.

``{**settings, **overrides}`` copies every entry to change a few of them, for each call again. A
view needs no copy: it looks into the overrides first and into the shared settings after that.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterator, Mapping
from typing import Any, TypeVar

K = TypeVar("K", bound=Hashable)

_NOTHING: dict[Any, Any] = {}
#: Checked first, because asking whether a value is a mapping of some other kind takes longer.
_PLAIN = frozenset({str, int, float, bool, type(None), list, tuple})


def _is_mapping(value: object) -> bool:
    kind = type(value)
    return kind is dict or (kind not in _PLAIN and isinstance(value, Mapping))


class Overlay(Mapping[K, Any]):
    """Reads like ``{**base, **override}``, in the same order, and cannot be written to.

    With ``nested=True``, a mapping that overrides a mapping is laid over it in the same way,
    instead of replacing it. Mappings inside are handed out as read-only views too. Other values
    are the original objects: do not change a list you got from here.

    The view holds no copy, so later changes of ``base`` and ``override`` are visible in it. For
    settings that must not change during a call, replace the shared mapping as a whole instead of
    changing it in place, or take :meth:`to_dict`.

    Reading is safe from several threads as long as nobody changes the size of the two mappings
    while somebody iterates over the view, as with any dictionary.
    """

    __slots__ = ("_base", "_nested", "_override")

    def __init__(
        self, base: Mapping[K, Any], override: Mapping[K, Any], *, nested: bool = False
    ) -> None:
        if not (_is_mapping(base) and _is_mapping(override)):
            raise TypeError("base and override must be mappings")
        self._base = base
        self._override = override
        self._nested = nested

    def __getitem__(self, key: K) -> Any:
        # Asked with ``in`` first: a defaultdict would make an entry for a key it does not have.
        if key in self._override:
            value = self._override[key]
            if self._nested and _is_mapping(value) and key in self._base:
                below = self._base[key]
                if _is_mapping(below):
                    return Overlay(below, value, nested=True)
        elif key in self._base:
            value = self._base[key]
        else:
            raise KeyError(key)
        if type(value) is not Overlay and _is_mapping(value):
            return Overlay(value, _NOTHING)
        return value

    def __contains__(self, key: object) -> bool:
        return key in self._override or key in self._base

    def __iter__(self) -> Iterator[K]:
        yield from self._base
        for key in self._override:
            if key not in self._base:
                yield key

    def __len__(self) -> int:
        return len(self._base) + sum(key not in self._base for key in self._override)

    def __repr__(self) -> str:
        """Without the values: settings may hold secrets, and a ``repr`` ends up in logs."""
        return f"<Overlay of {len(self)} entries, {len(self._override)} overridden>"

    def to_dict(self) -> dict[K, Any]:
        """The merged copy after all, made of plain dictionaries, for code that insists on one."""
        return {
            key: value.to_dict() if isinstance(value, Overlay) else value
            for key, value in self.items()
        }
