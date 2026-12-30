"""The usual way: copy all settings, then write the overrides into the copy."""

from __future__ import annotations

from collections.abc import Hashable, Mapping
from typing import Any, TypeVar

K = TypeVar("K", bound=Hashable)


def merged(
    base: Mapping[K, Any], override: Mapping[K, Any], *, nested: bool = False
) -> dict[K, Any]:
    """A new dictionary. With ``nested``, inner mappings are merged too, each into a copy."""
    result = dict(base)
    for key, value in override.items():
        below = result.get(key)
        if nested and isinstance(value, Mapping) and isinstance(below, Mapping):
            value = merged(below, value, nested=True)
        result[key] = value
    return result
