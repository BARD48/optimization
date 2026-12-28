"""The usual way: the request keeps its payload until the request itself is gone."""

from __future__ import annotations

from typing import Generic, TypeVar

T = TypeVar("T")


class Kept(Generic[T]):
    """A holder with the same interface that goes on referring to the value."""

    __slots__ = ("_value",)

    def __init__(self, value: T) -> None:
        self._value = value

    def take(self) -> T:
        return self._value
