"""The usual way: one build of the program for each variant, measured one after the other."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Generic, TypeVar

P = TypeVar("P")
T = TypeVar("T")


class SeparateBuilds(Generic[P]):
    """Builds a whole program around each variant."""

    def __init__(self, build: Callable[[T], P], variants: Mapping[str, T]) -> None:
        self.programs: dict[str, P] = {name: build(value) for name, value in variants.items()}

    def program(self, name: str) -> P:
        return self.programs[name]
