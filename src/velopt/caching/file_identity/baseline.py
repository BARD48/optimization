"""The usual way: read and parse the file at each call."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def parsed_each_time(parse: Callable[[str], T]) -> Callable[[str], T]:
    """The function as it is: always up to date, never cheap."""
    return parse
