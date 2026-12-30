"""The usual way: search, and report success if nothing comes back."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TypeVar

F = TypeVar("F")


def search(probe: Callable[[], Iterable[F]]) -> tuple[tuple[F, ...], bool]:
    """The findings, and whether all is well: no findings means yes."""
    findings = tuple(probe())
    return findings, not findings
