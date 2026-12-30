"""The usual way: whatever the request names, replaces the default."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from typing import Any, TypeVar

T = TypeVar("T")


def override(settings: T, options: Mapping[str, Any]) -> T:
    changed = {
        name: override(getattr(settings, name), value) if isinstance(value, Mapping) else value
        for name, value in options.items()
    }
    return dataclasses.replace(settings, **changed)  # type: ignore[type-var]
