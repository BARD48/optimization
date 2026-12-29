"""The usual way: run each version once and list the inputs whose outputs differ."""

from __future__ import annotations

from collections.abc import Hashable, Mapping
from typing import Any


def changed_inputs(
    old: Mapping[Hashable, Mapping[str, Any]], new: Mapping[Hashable, Mapping[str, Any]]
) -> list[Hashable]:
    """An input that only one run has counts as changed."""
    return [key for key in dict.fromkeys((*old, *new)) if old.get(key) != new.get(key)]
