"""The usual way: every answer has everything, and the caller takes what it needs."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import TypeVar

from velopt.io.opt_in_parts.optimized import RequestedParts

T = TypeVar("T")


def all_parts(
    always: Mapping[str, Callable[[], T]],
    optional: Mapping[str, Callable[[], T]],
    wanted: str | Iterable[str] | None = None,
) -> RequestedParts[T]:
    """All parts, whatever is wanted."""
    return RequestedParts({name: build() for name, build in {**always, **optional}.items()}, ())
