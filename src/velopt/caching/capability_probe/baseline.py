"""The usual way: try with the option each time, and fall back when it is refused."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import TypeVar

T = TypeVar("T")


class TryEachTime:
    """The interface of ``CapabilityMemory``; nothing is learned."""

    def __init__(self, refused: Callable[[Exception], bool]) -> None:
        self._refused = refused

    def call(
        self,
        target: Hashable,
        option: Hashable,
        with_option: Callable[[], T],
        without: Callable[[], T],
    ) -> T:
        try:
            return with_option()
        except Exception as error:
            if not self._refused(error):
                raise
        return without()
